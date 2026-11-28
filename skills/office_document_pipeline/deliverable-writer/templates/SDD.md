%% SDD — 소프트웨어 설계기술서 템플릿 v1 (deliverable-writer). 과제 낱말 없음.
%% 4·5장은 sdd-uml 스킬이 설계 모델(model.json)에서 만든다(CSU 별 액티비티·시퀀스·클래스 다이어그램, CSC 상세 클래스, CSU 설명·설계 제한사항·함수설명).
%%   이 템플릿의 4·5장은 자리다 — sdd-uml 결과 명세를 doc-writer merge 의 부분 목록에 넣어 이 자리를 바꾼다(장 제목은 sdd-uml 프로파일 headings 와 같다).
%% 앞 문서(인용 가능): SRS·HRS·SSS. 짝 문서 ICD 는 SDD 에 맞춘다 — SDD 쪽에서 ICD 를 가리킬 때는 짧은 ID(IE-0000)로.
%% 식별자: D-CSCI명-CSC명-기능구분-일련번호(3자리), 인터페이스 D-<체계 약어>-IEIR-일련번호. CSCI·CSC 는 project_facts.json csci·cscs.
%% 끝내기 전 점검: 4장 CSCI 구성 표·5장 CSC 목록·식별자 CSC명 표가 같다 · 6장 추적성의 R-·D- 식별자가 SRS·4장과 같다 · check_spec·check_pdf 오류 0.
%%[identifier]
#### 설계기술서 식별자 부여 규칙

소프트웨어 설계기술서 식별자의 부여 형식은 다음과 같다.

표: 소프트웨어 설계기술서 식별자 부여 형식
| 구분 | 내용 |
|---|---|
| 식별자 형식 | D-CSCI명-CSC명-기능구분-일련번호 |
| 식별자 사례 | D-AAA-BBB-SFR-001 |

#### 인터페이스 식별자 부여 규칙

인터페이스 식별자의 부여 형식은 다음과 같다.

표: 인터페이스 식별자 부여 형식
| 구분 | 내용 |
|---|---|
| 식별자 형식 | D-${project.system_code}-IEIR-일련번호 |
| 식별자 사례 | D-${project.system_code}-IEIR-001 |

#### 설계기술서 식별자 기능구분

식별자 부여 시 기능구분은 다음과 같다.

표: 식별자 기능구분
| 기능 | 기능구분 | 비고 |
|---|---|---|
| 소프트웨어 기능 | SFR | Software Functional Requirement |
| 내외부 인터페이스 | IEIR | Internal & External Interface Requirement |
| 내부 데이터 처리 | IDR | Internal Data Requirement |
| 안전 및 보안 | SSR | Safety & Security Requirement |
| 환경 및 컴퓨터자원 | ECRR | Environment & Computer Resource Requirement |
| 소프트웨어 품질(신뢰성 포함) | SQR | Software Quality Requirement |
| 기타(인원, 교육, 군수 등) | ETR | Etc Requirement |

#### 설계기술서 식별자 CSCI명

표: 식별자 CSCI명
| 장비 | 장비명 | 비고 |
|---|---|---|
${rows:csci:name|abbr|eng}

#### 설계기술서 식별자 CSC명

표: 식별자 CSC명
| CSC | CSC 명 | 비고 |
|---|---|---|
${rows:cscs:name|abbr|eng}
%%[body]
# 소프트웨어 설계시 고려사항

## 설계 정책

### 개발 적용 모델

> 적용한 개발 모델(예: 점진적·반복 모델)과 그 까닭

### 자동화 도구

표: 자동화 도구
| 자동화 도구 기능 | 적용 Diagram |
|---|---|
| <도구 기능> | <다이어그램> |

### 개발방법론

> 적용한 개발방법론(예: 객체지향 분석·설계)

### 설계도구

표: UML 적용분야
| 적용 분야 | 적용 Diagram |
|---|---|
| 구조 설계 | 클래스 다이어그램 |
| 동작 설계 | 액티비티·시퀀스 다이어그램 |

### 마이크로 프로세스 탑재형 소프트웨어 설계

> 탑재형 소프트웨어 설계 고려사항, 없으면 ‘해당사항 없음’

## 모드 정보

> 소프트웨어 운용 모드와 모드별 동작

## 상용제품 활용방안

> 사용한 상용·공개 소프트웨어와 활용 방안, 없으면 ‘해당사항 없음’

## 보안방안

> 소프트웨어 보안 설계, 없으면 ‘해당사항 없음’

## 시스템 메시지관리 및 오류 대처방안

> 시스템 메시지(로그) 관리와 오류 대처 설계

## 재활용 방안

> 재사용한·재사용할 설계 요소

## 설계규칙

> 코딩·명명 규칙 등 설계 규칙

## 소프트웨어 패키징

> 배포 단위·설치 구성

# 시스템 형상항목의 구조설계

> 이 장은 sdd-uml 4장 결과로 바꾼다 — 설계 모델(model.json)로 sdd-uml build 를 돌리고 그 명세를 doc-writer merge 의 부분 목록에 넣는다(CSCI 구성·실행 개념도·CSU 별 다이어그램)

## 소프트웨어 형상항목

표: CSCI 구성
| CSCI | 장비명 | 비고 |
|---|---|---|
${rows:csci:abbr|name|eng}

## 단위 소프트웨어 간 실행개념

> 실행 개념도와 구성단위별 실행개념(sdd-uml 4.2)

## 인터페이스 설계

> CSCI 간·CSC 간 인터페이스 설계 — 상세는 ICD 를 짧은 ID(IE-0000·II-0000)로 가리킨다

## 데이터베이스 설계

> 데이터베이스·파일 설계, 없으면 ‘해당사항 없음’

# 소프트웨어 형상항목 상세설계

> 이 장은 sdd-uml 5장 결과로 바꾼다 — CSCI 마다 CSC 상세 클래스 다이어그램, CSU 설명·설계 제한사항·함수설명

${each:csci}
## ${item.name}

> ${item.name}(${item.abbr})의 CSC·CSU 상세설계 — sdd-uml 5장
${end}

# 요구사항 추적성

단위 소프트웨어별 할당된 요구사항의 추적성은 다음과 같다.

표: 요구사항 추적성
| SW 요구사항 명세서(SRS) 식별자 | 설계 식별자 |
|---|---|
| R-AAA-SFR-001 | D-AAA-BBB-SFR-001 |

# 참고사항

## 용어 및 약어 설명

표: 용어/약어 설명
| 순번 | 용어/약어 | 설명 |
|---|---|---|
${rows:glossary:#|term|desc}

## 기타 참고자료

> 본 문서 이해에 도움이 되는 기타 자료, 없으면 ‘해당사항 없음’
