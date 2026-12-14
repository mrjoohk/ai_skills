#!/usr/bin/env python3
"""
setup_sheets.py
Google Sheets에 daily_log, tomorrow_plan, projects 시트를 초기화합니다.
최초 1회만 실행하면 됩니다.

사용법:
  python3 setup_sheets.py --keys-dir /path/to/keys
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

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/calendar'
]

SHEETS_CONFIG = {
    'daily_log': {
        'headers': ['date', 'project', 'category', 'task', 'detail', 'status', 'hours', 'blocker'],
        'sample': ['2026-03-21', 'WebApp_v2', '개발', '로그인 API 구현', 'JWT 토큰 방식 구현', '🔄진행중', '3', '토큰 서버 연동 미완']
    },
    'tomorrow_plan': {
        'headers': ['date', 'project', 'task', 'priority', 'estimated_hours', 'source_task', 'calendar_synced'],
        'sample': ['2026-03-22', 'WebApp_v2', '인증 토큰 연동 완료', '🔴높음', '2', '로그인 API blocker 해소', 'FALSE']
    },
    'projects': {
        'headers': ['project_id', 'project_name', 'status', 'description'],
        'sample': ['PRJ-001', 'WebApp_v2', '진행중', '고객사 웹 플랫폼 리뉴얼']
    }
}


def get_credentials(keys_dir: str) -> Credentials:
    credentials_file = os.path.join(keys_dir, 'credentials.json')
    token_file = os.path.join(keys_dir, 'token_sheets_calendar.json')

    if not os.path.exists(credentials_file):
        raise FileNotFoundError(f"credentials.json 없음: {credentials_file}")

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
    if not os.path.exists(config_file):
        raise FileNotFoundError(f"gwork_config.json 없음: {config_file}")
    with open(config_file, 'r', encoding='utf-8') as f:
        return json.load(f)


def get_existing_sheets(service, spreadsheet_id: str) -> list:
    """스프레드시트의 기존 시트 이름 목록 반환."""
    spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    return [s['properties']['title'] for s in spreadsheet.get('sheets', [])]


def create_sheet(service, spreadsheet_id: str, sheet_name: str):
    """새 시트 추가."""
    request = {
        'addSheet': {
            'properties': {'title': sheet_name}
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={'requests': [request]}
    ).execute()
    print(f"  ✅ '{sheet_name}' 시트 생성 완료")


def setup_sheet(service, spreadsheet_id: str, sheet_name: str, config: dict):
    """시트에 헤더와 샘플 데이터 추가."""
    rows = [config['headers'], config['sample']]
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f'{sheet_name}!A1',
        valueInputOption='USER_ENTERED',
        body={'values': rows}
    ).execute()
    print(f"  ✅ '{sheet_name}' 헤더 및 샘플 데이터 추가 완료")


def main():
    parser = argparse.ArgumentParser(description='Google Sheets 시트 구조 초기화')
    parser.add_argument('--keys-dir', required=True, help='credentials.json이 있는 폴더 경로')
    args = parser.parse_args()

    print("🔧 Google Sheets 초기 설정 시작...")

    try:
        config = load_config(args.keys_dir)
        spreadsheet_id = config.get('spreadsheet_id')
        if not spreadsheet_id:
            raise ValueError("gwork_config.json에 spreadsheet_id가 없습니다.")

        creds = get_credentials(args.keys_dir)
        service = build('sheets', 'v4', credentials=creds)

        existing_sheets = get_existing_sheets(service, spreadsheet_id)
        print(f"기존 시트: {existing_sheets}")

        for sheet_name, sheet_config in SHEETS_CONFIG.items():
            print(f"\n📋 '{sheet_name}' 시트 처리 중...")
            if sheet_name not in existing_sheets:
                create_sheet(service, spreadsheet_id, sheet_name)
            else:
                # 기존 시트 헤더 확인
                result = service.spreadsheets().values().get(
                    spreadsheetId=spreadsheet_id,
                    range=f'{sheet_name}!A1:Z1'
                ).execute()
                if not result.get('values'):
                    print(f"  ⚠️  '{sheet_name}' 시트가 비어있어 헤더를 추가합니다.")
                    setup_sheet(service, spreadsheet_id, sheet_name, sheet_config)
                    continue
                else:
                    print(f"  ✅ '{sheet_name}' 시트가 이미 존재합니다. (건너뜀)")
                    continue

            setup_sheet(service, spreadsheet_id, sheet_name, sheet_config)

        print(f"\n🎉 설정 완료!")
        print(f"스프레드시트: https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit")

    except Exception as e:
        print(f"❌ 오류 발생: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
