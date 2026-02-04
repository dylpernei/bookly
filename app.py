from flask import Flask, render_template, request, jsonify, session
import anthropic
import os
from dotenv import load_dotenv
import secrets
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io
from order_tools import (
    search_order_by_id, 
    search_orders_by_email, 
    search_orders_by_status, 
    search_order_by_tracking,
    search_orders_by_book
)

load_dotenv()

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)

# Initialize Anthropic client
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

# Google Drive setup
class GoogleDriveKB:
    def __init__(self):
        self.creds = Credentials.from_authorized_user_file('token.json')
        self.service = build('drive', 'v3', credentials=self.creds)
        self.folder_id = os.environ.get("GDRIVE_FOLDER_ID")
    
    def search_and_retrieve(self, query, max_results=2):
        try:
            mime_query = "(mimeType='application/vnd.google-apps.document' or mimeType='application/pdf')"
            
            if self.folder_id:
                search_query = f"{mime_query} and fullText contains '{query}' and '{self.folder_id}' in parents and trashed=false"
            else:
                search_query = f"{mime_query} and fullText contains '{query}' and trashed=false"
            
            results = self.service.files().list(
                q=search_query,
                pageSize=max_results,
                fields="files(id, name, mimeType, webViewLink)"
            ).execute()
            
            files = results.get('files', [])
            
            docs = []
            for file in files:
                content = self.get_file_content(file['id'], file['mimeType'])
                if content:
                    docs.append({
                        'name': file['name'],
                        'url': file['webViewLink'],
                        'content': content[:2000]
                    })
            
            return docs
        except Exception as e:
            print(f"Error searching Drive: {e}")
            return []
    
    def get_file_content(self, file_id, mime_type):
        try:
            if 'google-apps.document' in mime_type:
                request = self.service.files().export_media(fileId=file_id, mimeType='text/plain')
            elif 'pdf' in mime_type:
                request = self.service.files().get_media(fileId=file_id)
            else:
                return None
            
            fh = io.BytesIO()
            downloader = MediaIoBaseDownload(fh, request)
            
            done = False
            while not done:
                status, done = downloader.next_chunk()
            
            return fh.getvalue().decode('utf-8', errors='ignore')
        except Exception as e:
            print(f"Error getting file: {e}")
            return None

# Initialize Google Drive
try:
    gdrive = GoogleDriveKB()
    print("✓ Google Drive connected")
except Exception as e:
    print(f"⚠️  Google Drive not available: {e}")
    gdrive = None

# Helper function to serialize content
def serialize_content(content):
    """Convert Anthropic content blocks to JSON-serializable format"""
    serialized = []
    for block in content:
        if block.type == "text":
            serialized.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            serialized.append({
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input
            })
    return serialized

# Session management
def get_session_history(agent_type):
    key = f'{agent_type}_history'
    if key not in session:
        session[key] = []
    return session[key]

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/chat/custom', methods=['POST'])
def chat_custom():
    """Custom approach - pre-fetch everything"""
    try:
        user_message = request.json.get('message')
        
        history = get_session_history('custom')
        history.append({"role": "user", "content": user_message})
        
        # Pre-fetch from Google Drive
        fetch_start = None
        drive_results = []
        if gdrive:
            import time
            fetch_start = time.time()
            drive_results = gdrive.search_and_retrieve(user_message, max_results=3)
            fetch_time = time.time() - fetch_start
        else:
            fetch_time = 0
        
        # Build system prompt
        system_prompt = """You are a customer support agent for Bookly, an online bookstore.

You help customers with:
- Order tracking and status
- Refund policies
- Shipping information
- General inquiries

IMPORTANT GUIDELINES:
- Only use information returned from tools
- If tools return no results, say "I couldn't find that information" - never guess
- NEVER invent order numbers, tracking numbers, customer emails, or policy details
- If you're unsure, offer to escalate: "Let me connect you with a specialist who can help"

You have access to:
- search_gdrive: Search company knowledge base for policies and information
- search_order: Look up order status by order ID (format: BK-XXXXXXXX)
- search_orders_by_email: Find all orders for a customer
- search_order_by_tracking: Track shipments

Use these tools when needed. Be friendly and helpful

Be friendly, helpful, and professional.\n\n"""
        
        if drive_results:
            system_prompt += "=== COMPANY KNOWLEDGE BASE ===\n\n"
            for doc in drive_results:
                system_prompt += f"Document: {doc['name']}\n"
                system_prompt += f"Content: {doc['content']}\n\n"
        
        # Call Claude
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=system_prompt,
            messages=history
        )
        
        assistant_message = response.content[0].text
        history.append({"role": "assistant", "content": assistant_message})
        
        session[f'custom_history'] = history
        session.modified = True
        
        return jsonify({
            'response': assistant_message,
            'tokens': response.usage.input_tokens + response.usage.output_tokens,
            'input_tokens': response.usage.input_tokens,
            'output_tokens': response.usage.output_tokens,
            'documents_fetched': len(drive_results),
            'fetch_time': fetch_time,
            'approach': 'custom'
        })
        
    except Exception as e:
        print(f"Error in chat_custom: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/chat/mcp', methods=['POST'])
def chat_mcp():
    """MCP approach - dynamic fetching"""
    try:
        user_message = request.json.get('message')
        
        history = get_session_history('mcp')
        history.append({"role": "user", "content": user_message})
        
        system_prompt = """You are a customer support agent for Bookly, an online bookstore.

You have access to:
- search_gdrive: Search company knowledge base for policies and information
- search_order: Look up order status by order ID (format: BK-XXXXXXXX)
- search_orders_by_email: Find all orders for a customer
- search_order_by_tracking: Track shipments

Use these tools when needed. Be friendly and helpful!"""
        
        # Define tools
        tools = [
            {
                "name": "search_gdrive",
                "description": "Search Google Drive for company policies, shipping info, refund policies, etc.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "What to search for"}
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "search_order",
                "description": "Search for a customer order by order ID (format: BK-XXXXXXXX)",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order ID to search for"}
                    },
                    "required": ["order_id"]
                }
            },
            {
                "name": "search_orders_by_email",
                "description": "Find all orders for a customer by their email address",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "email": {"type": "string", "description": "Customer email address"}
                    },
                    "required": ["email"]
                }
            },
            {
                "name": "search_order_by_tracking",
                "description": "Track an order by USPS tracking number",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "tracking_number": {"type": "string", "description": "Tracking number"}
                    },
                    "required": ["tracking_number"]
                }
            }
        ]
        
        # Call Claude
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=system_prompt,
            messages=history,
            tools=tools
        )
        
        total_tokens = response.usage.input_tokens + response.usage.output_tokens
        tool_calls = 0
        documents_fetched = 0
        
        # Handle tool use
        while response.stop_reason == "tool_use":
            tool_calls += 1
            
            serialized_content = serialize_content(response.content)
            history.append({"role": "assistant", "content": serialized_content})
            
            # Execute tools
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result_text = ""
                    
                    if block.name == "search_gdrive":
                        if gdrive:
                            drive_results = gdrive.search_and_retrieve(block.input['query'], max_results=2)
                            documents_fetched += len(drive_results)
                            
                            for doc in drive_results:
                                result_text += f"\nDocument: {doc['name']}\n"
                                result_text += f"Content: {doc['content']}\n"
                            
                            result_text = result_text if result_text else "No documents found."
                        else:
                            result_text = "Google Drive not available."
                    
                    elif block.name == "search_order":
                        result_text = search_order_by_id(block.input['order_id'])
                    
                    elif block.name == "search_orders_by_email":
                        result_text = search_orders_by_email(block.input['email'])
                    
                    elif block.name == "search_order_by_tracking":
                        result_text = search_order_by_tracking(block.input['tracking_number'])
                    
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_text
                    })
            
            history.append({"role": "user", "content": tool_results})
            
            # Continue
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                system=system_prompt,
                messages=history,
                tools=tools
            )
            
            total_tokens += response.usage.input_tokens + response.usage.output_tokens
        
        # Get final response
        assistant_message = ""
        for block in response.content:
            if hasattr(block, "text"):
                assistant_message += block.text
        
        history.append({"role": "assistant", "content": assistant_message})
        
        session[f'mcp_history'] = history
        session.modified = True
        
        return jsonify({
            'response': assistant_message,
            'tokens': total_tokens,
            'tool_calls': tool_calls,
            'documents_fetched': documents_fetched,
            'approach': 'mcp'
        })
        
    except Exception as e:
        print(f"Error in chat_mcp: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/clear/<agent_type>', methods=['POST'])
def clear_history(agent_type):
    session[f'{agent_type}_history'] = []
    session.modified = True
    return jsonify({'status': 'cleared'})

if __name__ == '__main__':
    print("\n✓ Starting Bookly Support Agent Demo...")
    print("✓ Open http://localhost:5000 in your browser\n")
    app.run(debug=True, port=5000)