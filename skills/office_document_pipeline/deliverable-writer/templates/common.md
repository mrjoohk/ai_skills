%% deliverable-writer 공통 템플릿 v1 — 표지·이력서(json 머리, new_spec 이 만든다)와 1·2장.
%% 문법: doc-writer 내용 명세 그대로 + new_spec 자리. '%%' 줄은 템플릿 메모(명세에 남지 않음).
%%   ${경로}                  한 값(project_facts.json 또는 문서 종류 값). 없으면 그대로 남아 check_spec 이 오류로 잡는다.
%%   ${rows:경로:키|키|…}     줄 하나 → 표 줄 여러 개(목록의 각 항목). 값이 목록이면 칸 안 <br> 로 잇는다. 키 # = 순번, =글자 = 고정 글자 칸.
%%   ${list:경로}             줄 하나 → '- 항목' 여러 개.   ${paras:경로} 줄 하나 → 문단 여러 개.
%%   ${header:경로} 열 이름 목록 → 표 머리 두 줄.  ${docrows:경로} 관련 문서 목록 → 그 문서의 열 순서대로 줄(only 로 문서 종류 거름).
%%   ${figure:경로}           {caption, file, size:[가로,세로]} → 그림 줄.  ${summary} 문서 요약 표 줄.  ${chapters} 3장부터 장 뼈대.
%%   ${identifier} 식별자 절 본문, ${chapters} 3장부터 — 문서 종류 템플릿 templates/<종류>.md 의 %%[identifier]·%%[body](없으면 작성 필요·장 뼈대).
%%   ${need:안내}             '> 안내' 미작성 줄 (doc-writer 가 '※ 작성 필요:' 를 붙여 쓰고 '추가 내용 필요'로 보고).
%% 값이 없는 rows·list·paras·figure 는 '> <경로> …' 미작성 줄(표 안이면 '작성 필요' 칸)로 바뀐다.
%% 표기(P-208 D-141): 장 '개요'·'관련 문서', 2장 '정부문서'·'비정부문서', 캡션 띄어 쓴 꼴, 일자 끝 마침표 없음.
# 개요

## 적용범위

표: 적용범위 식별
| 구분 | 내용 |
|---|---|
| 장비명 | ${project.system} |
| 모델번호 | ${project.model_no} |
| 장비약어 | ${project.system_abbr} |
| 버전번호 | ${project.system_version} |

## ${doc.overview_heading}

표: 체계 개발 개요
| 개발비 투자주체 | 연구개발 수행주체 | 개발 기간 | 전력화 |
|---|---|---|---|
| ${development.investor} | ${development.performer} | ${development.period} | ${development.fielding} |

${paras:development.overview}

${figure:development.figure}

### 체계 개발 경위

${list:development.history}

### 관련 기관

표: 관련 기관
| 구분 | 기관 | 부서 | 내용 |
|---|---|---|---|
${rows:organizations:role|name|dept|duties}

### 운용 사이트

${paras:development.site}

## 문서 개요

### 문서 목적

${doc.purpose}

### 문서 내용의 요약

표: 문서 요약
| 구분 | 내용 |
|---|---|
${summary}

### 보안 및 주의사항

${list:doc.security}

### ${doc.identifier_heading}

${identifier}

# 관련 문서

${doc.related_intro}

## 정부문서

표: 정부문서
${header:doc.related_docs_columns}
${docrows:related_documents.government}

## 비정부문서

표: 비정부문서
${header:doc.related_docs_columns}
${docrows:related_documents.non_government}

${chapters}
