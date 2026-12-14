#!/usr/bin/env python3
"""
append_log.py
오늘 한 일을 Google Sheets daily_log 시트에 append합니다.

사용법:
  python3 append_log.py --keys-dir /path/to/keys --data '[{...}]'

keys-dir 에는 다음 파일이 있어야 합니다:
  - credentials.json  (Google OAuth2 credentials)
  - gwork_config.json (spreadsheet_id 포함)
  - token_sheets.json (최초 인증 후 자동 생성)
"""

import os
import sys
import json
import argparse
from datetime import date

# Google API 패키지 설치 확인
try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
except ImportError:
    print("필요한 패키지를 설치합니다...")
    os.system("pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client --break-system-packages -q")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
SHEET_NAME = 'daily_log'
HEADER_ROW = ['date', 'project', 'category', 'task', 'detail', 'status', 'hours', 'blocker']


def get_credentials(keys_dir: str) -> Credentials:
    """Google OAuth2 인증 처리. 최초 실행 시 브라우저 인증 필요."""
    credentials_file = os.path.join(keys_dir, 'credentials.json')
    token_file = os.path.join(keys_dir, 'token_sheets.json')

    if not os.path.exists(credentials_file):
        raise FileNotFoundError(
            f"credentials.json을 찾을 수 없습니다: {credentials_file}\n"
            "Google Cloud Console에서 OAuth2 credentials를 다운로드해서 해당 경로에 저장하세요."
        )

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
    """gwork_config.json에서 설정 로드."""
    config_file = os.path.join(keys_dir, 'gwork_config.json')
    if not os.path.exists(config_file):
        raise FileNotFoundError(
            f"gwork_config.json을 찾을 수 없습니다: {config_file}\n"
            "다음 내용으로 파일을 생성하세요:\n"
            '{"spreadsheet_id": "YOUR_SPREADSHEET_ID"}'
        )
    with open(config_file, 'r', encoding='utf-8') as f:
        return json.load(f)


def ensure_sheet_header(service, spreadsheet_id: str):
    """daily_log 시트가 없거나 헤더가 없으면 초기화."""
    try:
        result = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=f'{SHEET_NAME}!A1:H1'
        ).execute()
        values = result.get('values', [])
        if not values:
            # 헤더 추가
            service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range=f'{SHEET_NAME}!A1:H1',
                valueInputOption='USER_ENTERED',
                body={'values': [HEADER_ROW]}
            ).execute()
            print(f"'{SHEET_NAME}' 시트에 헤더를 추가했습니다.")
    except Exception as e:
        print(f"시트 헤더 확인 중 오류 (계속 진행): {e}")


def append_to_sheet(keys_dir: str, data: list) -> dict:
    """오늘 날짜로 작업 데이터를 daily_log 시트에 append."""
    config = load_config(keys_dir)
    spreadsheet_id = config.get('spreadsheet_id')
    if not spreadsheet_id:
        raise ValueError("gwork_config.json에 spreadsheet_id가 없습니다.")

    creds = get_credentials(keys_dir)
    service = build('sheets', 'v4', credentials=creds)

    ensure_sheet_header(service, spreadsheet_id)

    today = date.today().strftime('%Y-%m-%d')
    rows = []
    for entry in data:
        rows.append([
            today,
            entry.get('project', ''),
            entry.get('category', ''),
            entry.get('task', ''),
            entry.get('detail', ''),
            entry.get('status', ''),
            str(entry.get('hours', '')),
            entry.get('blocker', '')
        ])

    body = {'values': rows}
    result = service.spreadsheets().values().append(
        spreadsheetId=spreadsheet_id,
        range=f'{SHEET_NAME}!A:H',
        valueInputOption='USER_ENTERED',
        insertDataOption='INSERT_ROWS',
        body=body
    ).execute()

    updated = result.get('updates', {}).get('updatedRows', len(rows))
    return {
        'success': True,
        'date': today,
        'rows_added': updated,
        'spreadsheet_url': f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
    }


def main():
    parser = argparse.ArgumentParser(description='오늘 한 일을 Google Sheets에 기록')
    parser.add_argument('--keys-dir', required=True, help='credentials.json이 있는 폴더 경로')
    parser.add_argument('--data', required=True, help='JSON 배열 형식의 작업 데이터')
    args = parser.parse_args()

    try:
        data = json.loads(args.data)
        if not isinstance(data, list):
            data = [data]
        result = append_to_sheet(args.keys_dir, data)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({'success': False, 'error': str(e)}, ensure_ascii=False, indent=2))
        sys.exit(1)


if __name__ == '__main__':
    main()
