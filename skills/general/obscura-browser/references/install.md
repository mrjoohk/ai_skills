# Obscura 설치 (Windows x64)

사용자가 설치를 요청한 PC에서만 한다. 공식 배포처는 [h4ckf0r0day/obscura](https://github.com/h4ckf0r0day/obscura/releases)(Apache-2.0)다. 이름이 비슷한 저장소나 npm 패키지를 쓰지 않는다.

확인한 판: **v0.3.0**, `obscura-x86_64-windows.zip`(73.2 MB), SHA-256 `953de759aef7839876a03423cd905d64ad79a334be28bce4bc1cec642acea579`

## 1. 받아서 풀기

기본판을 쓴다. `-stealth`는 자동화 차단 회피용이고 `-no-render`는 스크린샷을 찍지 못한다. DLL은 실행 파일과 같은 폴더에 둔다.

```powershell
$v = 'v0.3.0'; $sha = '953de759aef7839876a03423cd905d64ad79a334be28bce4bc1cec642acea579'
$base = "$HOME\.local\share\obscura"; $zip = "$env:TEMP\obscura-$v.zip"
curl.exe -fL -o $zip "https://github.com/h4ckf0r0day/obscura/releases/download/$v/obscura-x86_64-windows.zip"
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha) { throw 'SHA-256이 다름: 설치하지 않는다' }
New-Item -ItemType Directory -Force "$base\$v", "$base\fonts" | Out-Null
Expand-Archive $zip "$base\$v"
New-Item -ItemType Junction "$base\current" -Target "$base\$v" | Out-Null
Copy-Item C:\Windows\Fonts\malgun.ttf, C:\Windows\Fonts\malgunbd.ttf "$base\fonts"
& "$base\current\obscura.exe" --version
```

- 실행 파일에 코드 서명이 없다. 보안 프로그램이나 Smart App Control이 막으면 끄지 말고 사용자에게 알린다.
- 시스템 글꼴을 읽지 않으므로 글꼴 폴더가 없으면 스크린샷의 한글이 네모로 나온다.

## 2. 에이전트에 등록

```powershell
$o = "$HOME\.local\share\obscura\current\obscura.exe"; $f = "$HOME\.local\share\obscura\fonts"
claude mcp add -s user obscura -- $o mcp --slim --font-dir $f
codex mcp add obscura -- $o mcp --slim --font-dir $f
```

명령줄에서도 쓰려면 사용자 PATH에 `%USERPROFILE%\.local\share\obscura\current`를 더한다. 이미 열려 있던 앱과 세션은 다시 시작해야 도구와 PATH가 보인다.

## 3. 확인

```powershell
claude mcp get obscura
codex mcp get obscura
obscura fetch https://example.com --eval "document.title"
```

새 세션에서 공개 페이지의 제목을 물어 `obscura` 도구를 고르는지 본다.

## 새 판으로 바꾸기와 제거

- 새 판: GitHub 릴리스의 SHA-256을 확인해 새 버전 폴더에 풀고, 시험한 뒤 `current` 정션만 바꾼다. 이 문서의 버전과 해시도 고친다.
- 제거: `claude mcp remove obscura -s user`, `codex mcp remove obscura`, PATH 항목 삭제, `~/.local/share/obscura` 폴더 삭제.
