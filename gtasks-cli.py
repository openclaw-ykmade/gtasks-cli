#!/usr/bin/env python3
import os, sys, json, pickle, urllib.parse, base64, hashlib, secrets
import os
os.environ['OAUTHLIB_RELAX_TOKEN_SCOPE'] = '1'
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/tasks']
CLIENT_SECRETS_FILE = '/home/node/.config/google/client_secret.json'
TOKEN_FILE = '/home/node/.config/google/tasks_token.pickle'
FLOW_FILE = '/home/node/.config/google/tasks_flow.pkl'

def load_client_config():
    with open(CLIENT_SECRETS_FILE, "r") as f:
        return json.load(f)

def generate_pkce():
    code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("utf-8").rstrip("=")
    code_challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).decode("utf-8").rstrip("=")
    return code_verifier, code_challenge

def cmd_auth():
    print("="*70)
    print("Google Tasks OAuth - Step 1/2")
    print("="*70)
    print()
    client_config = load_client_config()
    code_verifier, code_challenge = generate_pkce()
    flow = Flow.from_client_config(client_config, scopes=SCOPES, redirect_uri="http://localhost:8080")
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        code_challenge=code_challenge,
        code_challenge_method="S256")
    with open(FLOW_FILE, "wb") as f:
        pickle.dump({"client_config": client_config, "state": state, "code_verifier": code_verifier}, f)
    print("1. Open this URL in your browser:")
    print()
    print(auth_url)
    print()
    print("2. Login as openclaw@yukai.dev and authorize")
    print("3. Copy the full redirect URL")
    print("4. Run: python3 /home/node/gtasks-cli.py callback")
    print("="*70)

def cmd_callback():
    if not os.path.exists(FLOW_FILE):
        print("Error: Run auth first"); return
    print("Paste redirect URL:")
    url = input("> ").strip()
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    if "code" not in params:
        print("Error: No code"); return
    code = params["code"][0]
    with open(FLOW_FILE, "rb") as f:
        flow_data = pickle.load(f)
    flow = Flow.from_client_config(flow_data["client_config"], scopes=SCOPES, redirect_uri="http://localhost:8080", state=flow_data["state"])
    flow.fetch_token(code=code, code_verifier=flow_data["code_verifier"], include_client_id=True)
    creds = flow.credentials
    with open(TOKEN_FILE, "wb") as f:
        pickle.dump(creds, f)
    os.remove(FLOW_FILE)
    print("SUCCESS! Token saved.")

def get_service():
    if not os.path.exists(TOKEN_FILE):
        print("Not authenticated"); return None
    with open(TOKEN_FILE, "rb") as f:
        creds = pickle.load(f)
    return build("tasks", "v1", credentials=creds)

def cmd_list():
    service = get_service()
    if not service: return
    results = service.tasklists().list(maxResults=10).execute()
    items = results.get("items", [])
    if not items: print("No lists"); return
    for item in items:
        print("  - " + item["title"])

def cmd_tasks():
    service = get_service()
    if not service: return
    show_all = "--all" in sys.argv
    results = service.tasks().list(tasklist="@default", showCompleted=show_all, showHidden=False).execute()
    items = results.get("items", [])
    if not items: print("No tasks"); return
    for item in items:
        status = "[x]" if item.get("status") == "completed" else "[ ]"
        print(status + " " + item["title"])

def cmd_add():
    if len(sys.argv) < 3:
        print("Usage: python3 gtasks-cli.py add Title [--due DATE]"); return
    service = get_service()
    if not service: return
    title = sys.argv[2]
    due = None
    for i, arg in enumerate(sys.argv):
        if arg == "--due" and i + 1 < len(sys.argv):
            due = sys.argv[i + 1]; break
    body = {"title": title}
    if due: body["due"] = due + "T00:00:00.000Z"
    result = service.tasks().insert(tasklist="@default", body=body).execute()
    print("Added: " + result["title"])

def cmd_done():
    if len(sys.argv) < 3:
        print("Usage: python3 gtasks-cli.py done fragment"); return
    service = get_service()
    if not service: return
    fragment = sys.argv[2].lower()
    results = service.tasks().list(tasklist="@default").execute()
    items = results.get("items", [])
    matches = [item for item in items if fragment in item["title"].lower()]
    if not matches: print("No match for " + fragment); return
    if len(matches) > 1:
        print("Multiple matches:")
        for m in matches: print("  - " + m["title"])
        return
    task = matches[0]
    task["status"] = "completed"
    service.tasks().update(tasklist="@default", task=task["id"], body=task).execute()
    print("Completed: " + task["title"])

def main():
    if len(sys.argv) < 2:
        print("Commands: auth, callback, list, tasks, add, done"); return
    cmd = sys.argv[1]
    commands = {"auth": cmd_auth, "callback": cmd_callback, "list": cmd_list,
                "tasks": cmd_tasks, "add": cmd_add, "done": cmd_done}
    if cmd in commands:
        commands[cmd]()
    else:
        print("Unknown: " + cmd)

if __name__ == "__main__":
    main()
