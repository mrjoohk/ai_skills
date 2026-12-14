#!/usr/bin/env python3
"""
read_projects.py
Google Sheets의 projects 시트에서 활성 프로젝트 목록을 조회합니다.

사용법:
  python3 read_projects.py --keys-dir /path/to/keys
"""

import os
import sys
import json
import argparse

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
except ImportError:
    os.system("pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client --break-system-packages -q")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/spreadsheets.readonly']


def get_credentials(keys_dir: str) -> Credentials:
    credentials_file = os.path.join(keys_dir, 'credentials.json')
    token_file = os.path.join(keys_dir, 'token_sheets.json')

    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_file, 'w') as token:
            token.write(creds.to_json())

    return creds


def load_config(keys_dir: str) -> dict:
    config_file = os.path.join(keys_dir, 'gwork_config.json')
    with open(config_file, 'r', encoding='utf-8') as f:
        return json.load(f)


def read_projects(keys_dir: str) -> list:
    """projects 시트에서 진행중인 프로젝트 목록 반환."""
    config = load_config(keys_dir)
    spreadsheet_id = config.get('spreadsheet_id')

    creds = get_credentials(keys_dir)
    service = build('sheets', 'v4', credentials=creds)

    result = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range='projects!A:D'
    ).execute()

    values = result.get('values', [])
    if not values or len(values) < 2:
        return []

    headers = [h.lower() for h in values[0]]
    projects = []
    for row in values[1:]:
        if not row:
            continue
        project = {}
        for i, h in enumerate(headers):
            project[h] = row[i] if i < len(row) else ''

        # 진행중인 프로젝트만 반환
        status = project.get('status', '').strip()
        if status in ('진행중', '활성', 'active', ''):
            projects.append({
                'project_id': project.get('project_id', ''),
                'project_name': project.get('project_name', ''),
                'description': project.get('description', '')
            })

    return projects


def main():
    parser = argparse.ArgumentParser(description='Google Sheets에서 프로젝트 목록 조회')
    parser.add_argument('--keys-dir', required=True, help='credentials.json이 있는 폴더 경로')
    args = parser.parse_args()

    try:
        projects = read_projects(args.keys_dir)
        print(json.dumps({'success': True, 'projects': projects}, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({'success': False, 'error': str(e), 'projects': []}, ensure_ascii=False, indent=2))
        sys.exit(1)


if __name__ == '__main__':
    main()
