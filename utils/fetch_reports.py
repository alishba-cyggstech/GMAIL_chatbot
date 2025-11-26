import os
import requests
import json
from dotenv import load_dotenv
from openai import OpenAI
from datetime import datetime

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY)
API_BASE_URL = "http://3.140.203.61"

def extract_event_params(text):

    current_date = datetime.now().strftime("%Y-%m-%d")
    prompt = f"""
You are an expert at extracting API query parameters from a user's natural-language request. The endpoint is:
GET /db/emails/?date=<date>&start_date=<YYYY-MM-DD>&end_date=<YYYY-MM-DD>

Current date: {current_date}

Given a user query, extract the appropriate parameters:
• date - Use this for a SINGLE SPECIFIC date (e.g., "yesterday", "today", "April 1, 2025")
• start_date and end_date - Use these ONLY for DATE RANGES (e.g., "from X to Y", "between X and Y")

Guidelines:
1. Convert explicit dates (e.g. "April 1, 2025", "1/4/2025", "2025.04.01") into "YYYY-MM-DD".  
2. Resolve relative dates ("today", "yesterday", "last week") using current date: {current_date}.  
3. **IMPORTANT**: For a SINGLE date (e.g., "yesterday", "today", "April 1"), use ONLY the "date" parameter, NOT start_date.
4. For date ranges like "from X to Y", "between X and Y", or "last week" (multiple days), use start_date and end_date.
5. For "onwards" queries (e.g., "from 2023 onwards"), use start_date for the specified date and end_date as {current_date}.
6. For "last week" or "last month", calculate the range and use start_date and end_date.
7. Omit any key for which no value was found.
8. Output only a JSON object with the extracted keys and no extra fields or commentary.

Examples:
- "yesterday" → {{"date": "2025-11-25"}}
- "today" → {{"date": "{current_date}"}}
- "April 1, 2025" → {{"date": "2025-04-01"}}
- "from April 1 to April 15" → {{"start_date": "2025-04-01", "end_date": "2025-04-15"}}
- "last week" → {{"start_date": "2025-11-18", "end_date": "2025-11-24"}}

DO NOT include any explanations, code fences, or extra text at all.

User Query: {text}
"""

    response = openai_client.chat.completions.create(
        model="gpt-4o-search-preview",
        messages=[
            {"role": "system", "content": "You are an expert at extracting API query parameters. Always respond with valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        
    )
       
    raw = response.choices[0].message.content.strip()
    # Remove markdown code fences if present
    if raw.startswith("```json"):
        raw = raw[7:]
    if raw.startswith("```"):
        raw = raw[3:]
    if raw.endswith("```"):
        raw = raw[:-3]
    raw = raw.strip()

    try:
        params = json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError(f"Could not parse JSON from LLM output:\n{raw}")

    return params


def fetch_email_reports(query_params):
    """
    Fetch email reports from the API using extracted parameters.
    
    Args:
        query_params (dict): Dictionary containing date, start_date, and/or end_date
        
    Returns:
        dict: API response containing email data
    """
    endpoint = f"{API_BASE_URL}/db/emails"
    
    # Build query parameters
    params = {}
    
    if "date" in query_params:
        params["date"] = query_params["date"]
    if "start_date" in query_params:
        params["start_date"] = query_params["start_date"]
    if "end_date" in query_params:
        params["end_date"] = query_params["end_date"]
    
    # Optional: add senders filter if needed
    if "senders" in query_params:
        params["senders"] = query_params["senders"]
    
    # Optional: add limit parameter (default is 100)
    params["limit"] = query_params.get("limit", 100)
    
    try:
        print(f"Fetching from: {endpoint}")
        print(f"Query parameters: {params}")
        
        response = requests.get(endpoint, params=params, timeout=30)
        response.raise_for_status()
        
        data = response.json()
        
        # API returns 'messages' not 'emails' based on the Postman screenshot
        messages = data.get('messages', data.get('emails', []))
        print(f"Successfully fetched {len(messages)} emails")
        
        # Normalize the response to always use 'emails' key
        if 'messages' in data and 'emails' not in data:
            data['emails'] = data['messages']
        
        return data
        
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data from API: {e}")
        raise


def process_user_query(user_query):
    """
    Complete pipeline: extract parameters from query and fetch reports.
    
    Args:
        user_query (str): Natural language query from user
        
    Returns:
        dict: Email report data from API
    """
    print(f"\n--- Processing Query ---")
    print(f"User Query: {user_query}")
    
    # Step 1: Extract parameters
    try:
        params = extract_event_params(user_query)
        print(f"Extracted Parameters: {json.dumps(params, indent=2)}")
    except Exception as e:
        print(f"Error extracting parameters: {e}")
        raise
    
    # Step 2: Fetch reports
    try:
        report_data = fetch_email_reports(params)
        return report_data
    except Exception as e:
        print(f"Error fetching reports: {e}")
        raise

def get_email_by_index(emails, index):
    """
    Get a specific email by index from the list.
    
    Args:
        emails (list): List of email objects
        index (int): Index of the email to retrieve
        
    Returns:
        dict | None: Email object with all fields including HTML, or None if out of range.
    """
    if 0 <= index < len(emails):
        return emails[index]
    return None


def extract_html_from_emails(emails):
    """
    Extract HTML content from all emails.
    
    Args:
        emails (list): List of email objects
        
    Returns:
        list: List of dicts with email metadata and HTML content
    """
    html_emails = []
    
    for email in emails:
        html_content = email.get('html')
        if not html_content:
            continue

        html_emails.append({
            'id': email.get('_id'),
            # double check this key name matches your API: 'messageId' vs 'messageID'
            'messageId': email.get('messageId'),
            'subject': email.get('subject'),
            'from': email.get('from'),
            'date': email.get('date'),
            'dateISO': email.get('dateISO'),
            'html': html_content,
            'text': email.get('text', '')
        })
    
    return html_emails

def get_html_emails_for_query(user_query):
    """
    High-level helper:
      - takes a natural language query
      - fetches matching emails from the API
      - returns only the useful HTML-focused objects
    """
    report_data = process_user_query(user_query)
    emails = report_data.get('emails', report_data.get('messages', []))
    return extract_html_from_emails(emails)


# Example usage
if __name__ == "__main__":
    # Test queries
    test_queries = [
        "Show me emails from yesterday",
        # "Get all emails from April 1, 2025 to April 15, 2025",
        # "Fetch emails from 2023 onwards",
        # "Show me today's emails",
        # "Get emails between last Monday and today",
    ]
    
    for query in test_queries:
        try:
            result = process_user_query(query)
            emails = result.get('emails', result.get('messages', []))
            print(f"\nResult: Found {len(emails)} emails")
            if len(emails) > 0:
                print(f"First email subject: {emails[0].get('subject', 'N/A')}")
            print("=" * 50)
        except Exception as e:
            print(f"Failed to process query: {e}")
            print("=" * 50)

# if __name__ == "__main__":
#     test_queries = [
#         "Are you okay?",
#         "How many units were down yesterday?",
#         "Show me the report of 25th november",
#         "Give me reports from April 1 to April 30.",
#         "What happened with aim#99 yesterday?",
#         "Show unit-101 incidents from 2023 onwards.",
#         "Were aim unit 88 and aim 89 worked last week?",
#         "Get data for unit 7 and 8 on 1/4/2025.",
#         "Retrieve events for 2023 and 2024 involving unit 45.",
#         "Show me all incidents on 2025.05.20 related to aim-111.",
#         "What happened between 2024-02-15 and 2024-02-20 for aim unit 321"
#     ]

#     for q in test_queries:
#         print("===\nQuery:===", q)
#         try:
#             result = extract_event_params(q)
#             print("Extracted params: ", result)
#         except Exception as e:
#             print("Error:", e)