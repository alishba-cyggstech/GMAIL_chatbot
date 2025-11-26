import os
from dotenv import load_dotenv
from openai import OpenAI
import json
import re

# Load API key
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY)

# Intent Classification
def intent_extraction(query, history):
    prompt = f"""
    Given the user’s latest message and the full conversation history, determine which of the following intents best describes the user’s need of this query:

    - 'report_data': The user query is asking for fresh monitoring data report mentioning specific date.
    - 'follow_up_inquiry': The user query is drilling into something we’ve already fetched—referencing prior report data.
    - 'general_inquiry': The user is greeting or asking something random and isn’t asking for any particular monitoring report data.

    Return a single JSON object, like:
    {{ "intent": "report_data" }}

    Sentence: {query}
    History: {history}

    Do not ever reply with explanation or commentary—just valid JSON is all needed.

"""

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            temperature=0.0,
            messages=[
                {"role": "system", "content": "You are an intent classification assistant. Return a single valid JSON dict like {\"intent\": \"follow_up\"} and nothing else."},
                {"role": "user", "content": prompt}
            ]
        )
        content = response.choices[0].message.content.strip()

        # Extract JSON using regex to handle unexpected extra content
        match = re.search(r'\{.*\}', content)
        if match:
            return json.loads(match.group())
        else:
            raise ValueError(f"Invalid JSON response: {content}")

    except Exception as e:
        print(f"Error in intent classification: {e}")
        return {"intent": "none"}

#Example usage
if __name__ == "__main__":
    query = "what can i do to active these units?"
    history = [
        {"role": "user", "content": "How many units are currently not active?"},
        {"role": "assistant", "content": "32 units are currently not active."}
    ]
    result = intent_extraction(query, history)
    print(result)  # Output: {'intent': 'general_inquiry'}