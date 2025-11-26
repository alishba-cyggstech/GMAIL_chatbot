import os
import json
from dotenv import load_dotenv
from openai import OpenAI
from utils.intent_classification import intent_extraction
from utils.fetch_reports import get_html_emails_for_query

# Load environment
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY)

# Cache last fetched data
_last_data = {
    "emails": [],
    "email_count": 0,
    "query_date": None
}


def llm_chat(query, history, merged_data, stream=True):
    """
    Core LLM function - analyzes emails with full HTML context.
    Follows the same pipeline pattern as your gmail bot.
    """
    
    emails = merged_data.get("emails", [])
    email_count = merged_data.get("email_count", 0)
    query_date = merged_data.get("query_date", "unknown date")
    
    #print(f"📧 Email Data: {len(emails)} emails")
    #print(f"📊 Total Count: {email_count}")
    
    # Build email context with FULL HTML
    email_context = ""
    if emails:
        for i, email in enumerate(emails, 1):
            email_context += f"\n=== EMAIL {i} ===\n"
            email_context += f"Subject: {email.get('subject', 'N/A')}\n"
            email_context += f"From: {email.get('from', 'N/A')}\n"
            email_context += f"Date: {email.get('date', 'N/A')}\n\n"
            
            # Include FULL HTML - preserves tables, colors, everything
            if email.get('html'):
                email_context += f"HTML Content:\n{email['html']}\n\n"
            
            # Text backup
            if email.get('text'):
                email_context += f"Text Content:\n{email['text'][:1000]}...\n\n"
            
            email_context += "="*50 + "\n"
    else:
        email_context = "No email data currently loaded."
    
    system_prompt = f"""
You are a Monitoring Report Analysis Bot for Jobsite Sentry and AIM systems. You help users analyze daily monitoring reports that contain:

- Unit status summaries (Total Units, Down Units, Units in Shop, Percentages)
- Lists of down units (with color coding: RED background = critical/long-term down)
- Days since each unit went down
- Hardware issues (Hard Disk problems, Camera issues)
- Detailed tables with unit numbers, site names, and timestamps

**Critical Color Coding:**
- Units with "background-color:rgb(255,0,0)" or "background-color:rgb(255,0,0);color:rgb(255,255,255)" are CRITICAL/HIGH-PRIORITY down units
- These units have been down for extended periods

**Data Available:**
{email_context}

Total emails found: {email_count}
Query date: {query_date}

If email_count > 2, inform the user there are {email_count} total emails and they can ask for specific details.

**Guidelines:**
- Parse HTML tables to extract unit numbers, percentages, dates, site names
- Pay special attention to RED-HIGHLIGHTED units (they're critical)
- Extract specific unit details when asked
- Provide counts, percentages, and lists clearly
- If asked about specific units, search through the HTML tables
- Reference Monitor names if mentioned in emails
- Be precise with numbers and dates
- Never make up data - only use what's in the HTML

Answer the user's query now based on the monitoring report data provided.
"""

    # Build message history
    msgs = history.copy()
    msgs.insert(0, {"role": "system", "content": system_prompt})
    msgs.append({"role": "user", "content": query})
    
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            temperature=0.3,
            messages=msgs,
            stream=stream,
        )
        return response
    except Exception as e:
        print(f"❌ Primary model failed: {e}")
        try:
            # Fallback to mini
            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                temperature=0.3,
                messages=msgs,
                stream=stream,
            )
            return response
        except Exception as e2:
            print(f"❌ Fallback also failed: {e2}")
            raise Exception("Both primary and fallback models failed.")


def invocation(text, history):
    """
    Main invocation function - follows your gmail bot pipeline.
    Handles intent detection, data fetching, and response generation.
    """
    global _last_data
    
    # Detect intent
    intent = intent_extraction(text, history).get("intent", "general_inquiry")
    print(f"🎯 Intent detected: {intent}")
    
    # Quick greeting check
    greeting_like = any(word in text.strip().lower() for word in ["Asslamu Allikum", "AOA"])
    
    # Decide if we need to fetch NEW data
    should_fetch = intent == "report_data"
    
    if not should_fetch:
        # Use cached data for follow-up or general queries
        print("💾 Using cached data (follow-up or general inquiry)")
        
        merged = _last_data or {
            "emails": [],
            "email_count": 0,
            "query_date": None
        }
        
        # If it's just a greeting and no data, give a friendly nudge
        if greeting_like and not merged["emails"]:
            for chunk in [{"choices": [{"delta": {"content": "Hi! I can help you analyze monitoring reports. Try asking: 'Show me the report from yesterday' or 'Get emails from last week'"}}]}]:
                yield {"content": "Hi! I can help you analyze monitoring reports. Try asking: 'Show me the report from yesterday' or 'Get emails from last week'", "type": "text"}
            return
        
        # Generate response with cached data
        for raw in llm_chat(text, history, merged, stream=True):
            delta = raw.choices[0].delta
            content = getattr(delta, "content", None)
            if content:
                yield {"content": content, "type": "text"}
        return
    
    # === FETCH NEW DATA ===
    print("🔄 Fetching new email reports...")
    
    try:
        fresh_emails = get_html_emails_for_query(text)
    except Exception as e:
        print(f"❌ Fetch failed: {e}")
        yield {"content": f"Error fetching reports: {e}", "type": "text"}
        return
    
    # Update cache
    if fresh_emails:
        email_count = len(fresh_emails)
        print(f"✅ Fetched {email_count} emails")
        
        # Store all emails but limit what we send to LLM
        trimmed = fresh_emails[-2:] if email_count > 2 else fresh_emails
        
        _last_data["emails"] = trimmed
        _last_data["email_count"] = email_count
        _last_data["query_date"] = text  # Store original query as date context
    else:
        print("⚠️ No emails found")
        yield {"content": "No monitoring reports found for that date/range.", "type": "text"}
        return
    
    # Prepare merged data
    merged = _last_data or {
        "emails": [],
        "email_count": 0,
        "query_date": None
    }
    
    # Generate response with fresh data
    for raw in llm_chat(text, history, merged, stream=True):
        delta = raw.choices[0].delta
        content = getattr(delta, "content", None)
        if content:
            yield {"content": content, "type": "text"}


def reset_cache():
    """Reset the cached data."""
    global _last_data
    _last_data = {
        "emails": [],
        "email_count": 0,
        "query_date": None
    }
    print("✨ Cache reset!")


# CLI Interface
if __name__ == "__main__":
    print("=" * 60)
    print("📧 MONITORING REPORT CHATBOT")
    print("=" * 60)
    print("Commands: 'reset' to clear cache | 'quit' to exit")
    print("=" * 60)
    
    history = []
    
    while True:
        try:
            user_input = input("\n👤 You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("👋 Goodbye!")
                break
            
            if user_input.lower() == 'reset':
                reset_cache()
                history = []
                continue
            
            # Add to history
            history.append({"role": "user", "content": user_input})
            
            # Stream response
            print("\n🤖 Bot: ", end="", flush=True)
            full_response = ""
            
            for chunk in invocation(user_input, history):
                content = chunk.get("content", "")
                print(content, end="", flush=True)
                full_response += content
            
            print()  # New line after response
            
            # Add assistant response to history
            history.append({"role": "assistant", "content": full_response})
            
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")