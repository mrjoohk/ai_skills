# Windows에서 자주 걸리는 것

[공통 규칙](../../templates/project/GLOBAL_RULES.md)에는 매번 필요한 것만 둔다. 아래는 증상이 보일 때 찾아본다.

| 증상 | 피하는 법 |
|---|---|
| 한글이 깨지거나 `UnicodeDecodeError`가 난다 | 파일은 `encoding="utf-8"`을 적어 읽고 쓴다. 한글을 출력하는 Python은 `PYTHONIOENCODING=utf-8`로 실행한다 |
| `tasklist` 같은 Windows 도구의 출력을 읽다 오류가 난다 | cp949일 수 있다. 엄격한 UTF-8로 해석하지 않는다 |
| 역슬래시나 겹친 따옴표가 셸을 거치며 바뀐다 | 여러 줄 스크립트는 파일 도구로 파일에 쓴 뒤 실행한다 |
| `find`가 드라이브 전체를 훑거나 엉뚱하게 동작한다 | Git Bash의 `find`는 GNU find, cmd의 `find`는 글자 찾기다. 경로로 부르거나 다른 명령을 쓴다 |
| 작업 프로세스를 띄우는 Python이 끝없이 다시 시작된다 | 진입점을 `if __name__ == "__main__":`으로 감싼다 |
| exFAT 드라이브에서 폴더 이름 바꾸기가 가끔 실패한다 | 몇 번 다시 시도하거나, NTFS에서 만들어 결과를 복사한다 |
| 파일 전체가 바뀐 것으로 나온다 | 줄바꿈(CRLF, LF)이 바뀐 것이다. 원래 줄바꿈을 지켜 저장한다 |
