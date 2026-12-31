# 스킬 목록

활성 스킬 **42개**, 분류 **8개**. 정본은 skills/<분류>/<스킬>/이며 중복 진입점은 설치하지 않는다.

기본 운영은 정본 한 벌과 사용자 공용 링크다. [공용 설정기](../scripts/setup_shared_skills.py)는 PC별 경로를 연결하고 공통 진입 지침을 병합한다. [경로 조회기](../scripts/workspace_paths.py)는 AI_SKILLS_HOME 또는 상위 작업공간의 catalog로 스킬을 찾는다. 프로젝트 copy 설치는 고정 버전·독립 배포용으로 유지한다. [전환 계약](shared-skills-2026-10-31.md).

[공통 지침·태스크 분담 개선](global-rules-review-2026-10-26.md) · [문서 스킬 통합](document-skill-consolidation-2026-10-25.md) · [설치 정의](../skills/pipelines.json)

| 분류 | 용도 | 스킬 수 |
|---|---|---:|
| [engineering_pipeline](../skills/engineering_pipeline/README.md) | 엔지니어링 설계·구현·평가 | 15 |
| [coding_agent_pipeline](../skills/coding_agent_pipeline/README.md) | 외부 코딩 에이전트 연계 | 3 |
| [proposal_pipeline](../skills/proposal_pipeline/README.md) | 연구 제안서 작성 | 8 |
| [office_document_pipeline](../skills/office_document_pipeline/README.md) | Office·한글 문서 작업 | 5 |
| [domain_audits](../skills/domain_audits/README.md) | 도메인별 감사 | 3 |
| [agent_orchestration](../skills/agent_orchestration/README.md) | 에이전트 오케스트레이션 | 2 |
| [artifact_workflows](../skills/artifact_workflows/README.md) | HTML 산출물 생성 | 2 |
| [general](../skills/general/README.md) | 범용 프로젝트 기록·PC 자원 예약·작업 마감·브라우저 | 4 |

## 엔지니어링 설계·구현·평가

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [core-engineering](../skills/engineering_pipeline/core-engineering/SKILL.md) | Global rules for requirements, verification, and integration across projects. Defines the end-to-end design process from problem to unit functions. | 3 |
| [context-engineering](../skills/engineering_pipeline/context-engineering/SKILL.md) | CLAUDE.md·AGENTS.md·GEMINI.md 등 에이전트 설정 파일을 만들거나 정리한다. "PROJECT_RULES 줄여줘", "규칙 파일 정리", 프로젝트 맥락 동기화 요청에 사용한다. 기존 환경과 규칙을 확인해 맥락·태스크 분담·재개 지침을 병합하고, 커진 규칙 파일을 유효한 규칙과 이력으로 나눈다. | 1 |
| [req-elicitor](../skills/engineering_pipeline/req-elicitor/SKILL.md) | 문제 설명에서 요구사항을 뽑는다(Stage 1–4). "요구사항 뽑아줘", "문제 정의해줘", "설계 시작", "REQ 써줘", "프로젝트 시작", "requirements 만들어줘" 요청이나 requirements.md 없이 설계·구현을 시작하려 할 때 사용한다. problem_statement, clarification_log, assumptions_and_constraints, 그리고 관찰 가능한 합격 기준이 있는 requirements.md를 쓴다. | 8 |
| [if-designer](../skills/engineering_pipeline/if-designer/SKILL.md) | 요구사항에서 시스템 경계와 IF를 설계한다(Stage 5–6). "IF 설계해줘", "인터페이스 설계", "모듈 경계 잡아줘", "IF 분해해줘", "시스템 경계 설계", "if_list 만들어줘", "IF decomposition" 요청이나 requirements.md가 승인된 다음에 사용한다. 입출력 계약이 있는 if_list.md와 IF→UF 후보 트리 if_decomposition.md를 쓴다. | 5 |
| [uf-designer](../skills/engineering_pipeline/uf-designer/SKILL.md) | IF를 구현할 수 있는 UF 명세로 설계한다(Stage 7). "UF 설계해줘", "UF 블록 만들어줘", "유닛 함수 정의해줘", "uf.md 작성", "UF spec 써줘" 요청이나 if_decomposition.md가 승인된 다음에 사용한다. 입출력 계약, 알고리즘 요약, 예외 상황, 검증 계획을 적은 uf.md와 커버리지 검토를 쓴다. | 8 |
| [uf-chain-validator](../skills/engineering_pipeline/uf-chain-validator/SKILL.md) | UF 체인의 연결과 증거를 세 Gate로 검증한다. "UF 체인 검증", "3-Gate 검증", "커버리지 확인", "validate UF chain" 요청이나 UF 설계 직후, 병합 전에 사용한다. 구현·실행, 문서와 시험 계획의 일치, 증거 묶음의 완결을 따로 판정한다. 코드 품질 리뷰는 code-reviewer가 한다. | 8 |
| [uf-implementor](../skills/engineering_pipeline/uf-implementor/SKILL.md) | UF 명세를 시험과 함께 코드로 구현한다. "UF 구현해줘", "UF 코드 작성해줘", "implement UF", "code up the UF blocks" 요청에 사용한다. UF Block의 합격 기준으로 시험을 먼저 쓰고, 입출력 계약을 지키는 구현과 docstring을 만들어 확인한다. uf_if_coverage_review.md의 G2 통과가 필요하다. | 7 |
| [if-integrator](../skills/engineering_pipeline/if-integrator/SKILL.md) | 구현된 UF를 IF 모듈로 통합한다. "UF 통합해줘", "IF 모듈 만들어줘", "통합 시험 작성", "integrate UFs into IF", "create integration tests" 요청에 사용한다. 연결 코드, 공개 API, 통합 시험을 만들고 합친 결과가 IF의 입출력 계약과 합격 기준을 만족하는지 확인한다. | 3 |
| [uf-if-debug-mapper](../skills/engineering_pipeline/uf-if-debug-mapper/SKILL.md) | Maps UF/IF issues to code locations and generates a human-in-the-loop debugging plan. | 3 |
| [theory-decomposer](../skills/engineering_pipeline/theory-decomposer/SKILL.md) | 참고 구현이 없는 이론의 수식·동역학을 도출한다. "이론 분해해줘", "수식 유도해줘", "동역학 만들어줘", "지배방정식 도출", "수식 머지", "derive dynamics" 요청에 사용한다. 공개 구현이 있는지 먼저 확인하고, 이론을 원자 단위로 나눠 가정·유효 범위·출처가 있는 EQ Block(eq.md, theory_tree.md)으로 쓴다. 단위·좌표계·가정 호환과 결합 항 누락을 검사해 uf-implementor로 넘긴다. | 3 |
| [eval-planner](../skills/engineering_pipeline/eval-planner/SKILL.md) | 평가 지표·목표값·벤치마크 계획을 설계한다(Stage 8). "평가 계획 세워줘", "평가 기준 정해줘", "성공을 어떻게 재지", "define evaluation criteria" 요청에 사용한다. REQ·UF·IF나 설계 문서를 측정할 수 있는 지표로 바꿔 evaluation_plan.md를 쓴다. 제안서의 KPI·SoA 조사는 defense-kpi-benchmark가 한다. | 5 |
| [exp-runner](../skills/engineering_pipeline/exp-runner/SKILL.md) | 실험을 실행하고 결과와 실행 기록을 남긴다. "실험 돌려줘", "베이스라인 돌려줘", "사전 등록", "고정하고 실행", "학습 실행하고 기록해줘", "run experiments", "preregister" 요청에 사용한다. evaluation_plan.md대로 시드와 환경을 고정해 돌리고 evidence_pack/runs.yaml, env.yaml, results/를 쓴다. 모델 비교를 요청했는데 결과 데이터가 없을 때 eval-runner보다 먼저 쓴다. | 4 |
| [eval-runner](../skills/engineering_pipeline/eval-runner/SKILL.md) | 실험 결과로 지표를 계산하고 비교 보고서를 만든다. "지표 계산해줘", "결과 비교해줘", "결과 표 만들어줘", "compare these results", "calculate metrics" 요청에 사용한다. 평가 계획이나 지표 목록과 이미 나온 실험 결과가 있을 때 쓴다. 실험 실행은 exp-runner가 한다. | 4 |
| [ci-evidence-automation](../skills/engineering_pipeline/ci-evidence-automation/SKILL.md) | Automates CI checks, coverage gates, evidence packs, and regression reporting. | 6 |
| [fresh-eyes-auditor](../skills/engineering_pipeline/fresh-eyes-auditor/SKILL.md) | 맥락 없는 새 에이전트로 설계·구현을 감사한다. "지금까지 설계/구현 검토해줘", "독립 검증", "변경분 검토", "새 에이전트로 검토", "모호함, 억지, 오류, 환각 없는지 검토", "신선한 눈으로 봐줘", "무맥락 검토", "델타 검토", "fresh eyes review", "delta review" 요청에 사용한다. 지적의 인용을 확인한 뒤 자문 보고서로 낸다. 기계적 계약 검증은 uf-chain-validator, 코드 품질 리뷰는 code-reviewer가 한다. | 13 |

## 외부 코딩 에이전트 연계

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [repo-doc-writer](../skills/coding_agent_pipeline/repo-doc-writer/SKILL.md) | 코딩 에이전트용 문서, docs/ai 갱신, 설계의 저장소 반영, task 문서 요청에 사용한다. REQ·IF·UF 설계를 외부 코딩 에이전트가 구현에 쓸 개요·아키텍처·UF별 태스크 Markdown으로 바꾸거나 갱신한다. 진행 이력과 회고 요약은 project-summarizer가 한다. | 7 |
| [cursor-task-formatter](../skills/coding_agent_pipeline/cursor-task-formatter/SKILL.md) | 외부 코딩 에이전트에 붙여 넣을 구현·수정 프롬프트를 만든다. "Cursor 프롬프트 만들어줘", "구현 지시서 써줘", "fix prompt 만들어줘", "task prompt 생성해줘", "에이전트에 넘겨줄 내용 만들어줘" 요청에 사용한다. UF 명세(rd/uf.md)나 code-reviewer의 지적을 Cursor, Windsurf, Copilot, Codex·Gemini CLI 등이 추가 맥락 없이 실행할 수 있는 프롬프트로 바꾼다. | 3 |
| [code-reviewer](../skills/coding_agent_pipeline/code-reviewer/SKILL.md) | 코드의 계약·논리·품질을 리뷰한다. "코드 리뷰해줘", "구현 검토해줘", "버그 찾아줘", "PR 리뷰", "코드 확인해줘", "개선점 찾아줘", "review this code" 요청이나 구현이 끝나 병합 전에 확인할 때 사용한다. 누가 구현했든 UF/IF 계약과 요구사항에 대조해 심각도별 지적을 review_report.md로 낸다. 체인 연결과 증거 검사는 uf-chain-validator가 한다. | 2 |

## 연구 제안서 작성

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [defense-rfp-generator](../skills/proposal_pipeline/defense-rfp-generator/SKILL.md) | RFP가 없을 때 연구 주제로 합성 RFP를 만든다. "RFP 만들어줘", "RFP가 없어", "비슷한 RFP", "공모 문서 만들어줘", "모의 RFP", "유사 프로그램 찾아줘", "과제 공고 만들어줘", "주제만 있어" 요청에 사용한다. 유사 국내외 프로그램 5~7개를 조사해 기술 요구사항·평가 배점·납품물·일정이 담긴 RFP(.docx)와 분석 요약(.md)을 쓴다. defense-proposal-prep보다 먼저 실행한다. | 2 |
| [defense-proposal-prep](../skills/proposal_pipeline/defense-proposal-prep/SKILL.md) | 방산 제안서를 쓰기 전에 분석하고 전략을 세운다. "RFP 분석", "제안서 준비", "제안 전략 잡아줘", "혁신성 포지셔닝", "공모 문서 분석", "제안 전 준비", "사전 분석" 요청에 사용한다. RFP 분석, 요구사항 도출, 기능·TRL 갭 분석, 기술 벤치마킹, 혁신성·도전성 포지셔닝까지 전략 문서로 만든다. | 2 |
| [defense-kpi-benchmark](../skills/proposal_pipeline/defense-kpi-benchmark/SKILL.md) | 방산 제안서의 KPI와 목표치를 국내외 동향으로 정한다. "KPI 도출", "성능 목표 설정", "목표치 제안", "벤치마크 조사", "SoA 조사", "기술 수준 조사", "국내외 성능 비교", "정량 목표 근거" 요청에 사용한다. 이 KPI 표는 모든 제안서 섹션이 인용하는 정본이다. 엔지니어링 평가 지표와 임계값(evaluation_plan.md)은 eval-planner가 한다. | 2 |
| [defense-proposal-writer](../skills/proposal_pipeline/defense-proposal-writer/SKILL.md) | 연구 제안서의 장·절 본문과 장별 슬라이드를 작성하거나 수정한다. 연구 목표, 연구개발 방안, 기술 분석, 일정·예산·시험 계획 본문 요청에 사용한다. 개요·연구개발 방안·기술 분석·연구 계획·세부 계획을 출처와 사용자 양식에 맞춘다. RFP 분석·KPI 조사·최종 문서 병합은 해당 전문 스킬과 연결한다. | 13 |
| [defense-diagram](../skills/proposal_pipeline/defense-diagram/SKILL.md) | 방산 제안서용 개념도·구성도를 그린다. "개념도 그려줘", "블락다이어그램", "시스템 구성도", "기술 구조도", "R&D 개념도", "연구개발 개념도", "block diagram", "concept figure" 등 제안서 그림 요청에 사용한다. 일관된 디자인으로 만들며, 사용자 서식이 없으면 번들 design-system.md를 기본으로 쓴다. | 1 |
| [defense-wbs-tbs](../skills/proposal_pipeline/defense-wbs-tbs/SKILL.md) | 방산 제안서용 WBS·TBS·일정표를 그림과 xlsx로 만든다. "WBS 만들어줘", "TBS 만들어줘", "간트차트", "추진 일정", "마일스톤", "작업분류체계", "기술분류체계", "연구 일정" 요청에 사용한다. PPTX 슬라이드와 xlsx를 낸다. 본문의 WBS/TBS 서술(tech-analysis)과 일정 서술·성과평가(research-plan)는 defense-proposal-writer가 한다. | 0 |
| [defense-execution-manual](../skills/proposal_pipeline/defense-execution-manual/SKILL.md) | 방산 제안서 스킬의 실행 순서 매뉴얼(.docx)을 만든다. "실행 매뉴얼 만들어줘", "스킬 실행 순서", "제안서 작성 가이드", "스킬 사용 방법", "주제 넣고 매뉴얼", "execution manual" 요청에 사용한다. 연구 주제를 받아 제안서 공통 스킬과 defense-proposal-writer의 다섯 section을 어떤 순서와 입력으로 실행할지 안내한다. | 2 |
| [defense-proposal-assembler](../skills/proposal_pipeline/defense-proposal-assembler/SKILL.md) | 방산 제안서의 장별 산출물을 최종본 하나로 합친다. "제안서 합쳐줘", "최종본 만들어줘", "제안서 통합", "장별 슬라이드 병합", "제안서 마무리", "제안서 패키징", "assemble proposal" 요청에 사용한다. 1~5장 pptx, 그림, WBS/TBS를 병합하기 전에 장 사이의 KPI·TRL·예산·일정 수치를 대조해 불일치를 보고한다. | 0 |

## Office·한글 문서 작업

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [doc-writer](../skills/office_document_pipeline/doc-writer/SKILL.md) | Office·한글 문서의 판독, 기존 서식 채우기·수정, 내용 명세에서 기술문서 작성을 처리한다. .docx·.xlsx·.pptx·.hwp·.hwpx 및 앱 COM이 필요한 문서에 사용한다. | 82 |
| [office-drm-bridge](../skills/office_document_pipeline/office-drm-bridge/SKILL.md) | 한/글·Office 문서 작업의 기본 경로로, Windows의 앱 COM을 파일 요청으로 부른다. 판독, 필드 채우기, 치환, 새 문서 쓰기, 문서 끼워 넣기, 그림 작업에 사용한다. Windows 세션에서도 쓴다. sdd-uml·icd-writer가 설치돼 있으면 SDD·ICD 그림과 검사도 실행한다. 평문은 평문으로 처리할 수 있고 보호 원본은 보호를 유지한다. | 12 |
| [sdd-uml](../skills/office_document_pipeline/sdd-uml/SKILL.md) | 소스코드에서 SDD 4·5장의 UML 그림과 설명을 만든다. "SDD 다이어그램", "CSU 다이어그램", "함수설명", "소스코드로 설계서", "SDD 4장/5장", "상세 클래스 다이어그램", "액티비티·시퀀스·클래스 다이어그램"에 사용한다. 소스와 분석 문서(.md)를 SDD-UML 규격대로 PlantUML로 그려 검사하고 CSU 설명·설계 제한사항·함수설명과 함께 doc-writer로 한/글 문서를 만든다. | 19 |
| [icd-writer](../skills/office_document_pipeline/icd-writer/SKILL.md) | 인터페이스통제문서(ICD)를 작성하고 그림을 그린다. "ICD 작성", "ICD 그림", "인터페이스 구성도", "송수신 절차", "데이터 요소 표", "인터페이스통제문서"에 사용한다. 프로젝트의 ICD 규격대로 구성도·망 구성도·송수신 절차·상태도를 PlantUML로 그려 검사하고, C 구조체에서 데이터 요소 표 초안을 뽑아(struct2icd) doc-writer 명세로 한/글 ICD를 만든다. | 15 |
| [deliverable-writer](../skills/office_document_pipeline/deliverable-writer/SKILL.md) | 연구과제 산출물(SSS·SRS·SDD·ICD·SUM 등)의 명세를 시작하고 검사한다. "산출물 검사", "새 산출물 명세 시작", "명세 검사", "목차 쪽 확인", "PDF 대조", "완료 보고 전 확인", "공통 템플릿", "project_facts"에 사용한다. HRS·STD/STR·ATD/ATR도 다룬다. 과제 값 한 곳과 공통 템플릿으로 명세를 만들고(new_spec), 쓰기 전 명세(check_spec)와 쓴 뒤 PDF(check_pdf)를 본다. 문서 쓰기는 doc-writer·office-drm-bridge가 한다. | 16 |

## 도메인별 감사

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [gpu-hpc-guard](../skills/domain_audits/gpu-hpc-guard/SKILL.md) | Audits GPU/HPC memory footprint, complexity hotspots, and proposes chunking/streaming strategies for any compute-intensive workload. | 3 |
| [sim-physics-auditor](../skills/domain_audits/sim-physics-auditor/SKILL.md) | Audits physics and simulation consistency: units, dimensions, coordinate frames, numerical stability, and domain-specific invariants. | 3 |
| [rag-data-quality](../skills/domain_audits/rag-data-quality/SKILL.md) | Assesses RAG corpus quality: chunking, metadata, deduplication, coverage, and recall/rerank evaluation for any domain. | 3 |

## 에이전트 오케스트레이션

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [agent-orchestration](../skills/agent_orchestration/agent-orchestration/SKILL.md) | 복잡한 작업 분해, 병렬 작업 계획, 에이전트 역할 분담에 사용한다. 요청을 완료 기준·의존성·수정 범위가 있는 태스크로 나누고 메인·서브에이전트의 역할과 핸드오프를 설계한다. 실행은 agent-executor가 맡는다. | 6 |
| [agent-executor](../skills/agent_orchestration/agent-executor/SKILL.md) | 작업 계획 실행, 병렬 작업 진행, 특정 작업자 재실행, 결과 통합 요청에 사용한다. 서브에이전트를 실행하고 의존성·공유 파일·결과 검증을 조정한다. 계획 파일이 없으면 대화의 작업 계약으로 실행한다. | 3 |

## HTML 산출물 생성

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [dashboard-designer](../skills/artifact_workflows/dashboard-designer/SKILL.md) | 웹 대시보드의 화면 명세와 실행되는 HTML 틀을 만든다. "대시보드 만들어줘", "로그 뷰어", "학습 지표 보는 화면", "시뮬레이션 플레이백 UI", "객체 클릭하면 정보 뜨는 패널", "TensorBoard 임베딩", "GUI 형식화", "dashboard spec" 요청에 사용한다. 여섯 항목(목적·데이터, 배치, 상호작용, 위젯, 기술, 모양)을 물어 dashboard_spec.md를 쓰고 맞는 템플릿으로 시작 코드를 낸다. 모니터링 패널이나 모델·객체 조회 화면, UF 설계 전에 화면이 정해지지 않은 경우에도 쓴다. | 6 |
| [travel-planner-html](../skills/artifact_workflows/travel-planner-html/SKILL.md) | 여행 계획을 공유용 HTML 파일 하나로 만든다. "여행 계획 HTML로 만들어줘", "여행 일정 시각화", "지도 포함 여행 플래너", "공유용 여행 계획 파일", 여행 이야기 뒤 "이거 HTML로 뽑아줘"에 사용한다. 탭형 일정, Leaflet 지도, 체크리스트가 들어간다. | 6 |

## 범용 프로젝트 기록·PC 자원 예약·작업 마감·브라우저

| 스킬 | 용도 | 리소스 파일 수 |
|---|---|---:|
| [project-summarizer](../skills/general/project-summarizer/SKILL.md) | 프로젝트 요약·회고·인수인계 문서를 만들고 진척을 보여 준다. "지금까지 한 일 정리", "HANDOFF 줄여줘", "진척 얼마나 됐어", "진척률", summary 갱신 요청에 사용한다. 이력·결정·교훈·다음 단계를 요약에 병합하고, 길어진 인계 문서를 지금 상태와 이력으로 나눈다. 구현 태스크나 기술문서 본문 작성과 구별한다. | 4 |
| [resource-lease](../skills/general/resource-lease/SKILL.md) | GPU 작업과 1분 넘는 무거운 CPU 작업을 예약하고 실행한다. "GPU 점유", "자원 예약", "누가 GPU 쓰고 있나", "작업 멈췄나", "끊긴 작업 이어서", "resource lease" 요청에도 사용한다. 학습·추론·평가(Ollama 같은 로컬 LLM 호출 묶음 포함), 전체 시험·실험·벤치마크 전에 쓴다. 한 PC의 여러 세션·프로젝트가 예약 파일 하나를 함께 쓴다. | 5 |
| [work-cycle](../skills/general/work-cycle/SKILL.md) | 작업 한 단위를 마감하고 다음으로 잇는다. "커밋", "커밋하고 push", "다음 단계 진행해줘", "이어서 진행", "마무리해줘", "push하고 F88 고침", "중지된 부분 확인하고 이어서", "나머지도 전부 해줘" 요청이나 저장소의 코드·문서를 바꾼 작업을 끝낼 때 사용한다. 검사, 인계 기록 갱신, 비밀정보·대용량 확인, 커밋·push, 다음 항목 제안을 질문 한 번으로 묶는다. 커밋·push 권한을 새로 만들지 않는다. | 3 |
| [obscura-browser](../skills/general/obscura-browser/SKILL.md) | 에이전트의 기본 브라우저다. "이 페이지 읽어줘", "사이트에서 뽑아줘", "웹에서 확인해줘", "obscura"와 로그인이 필요 없는 웹 작업에 먼저 사용한다. 화면 없는 브라우저 Obscura로 페이지를 열고, 읽고, 추출하고, 클릭·입력하고, 스크린샷을 찍는다. 사용자의 로그인 세션이 필요하거나 사용자가 화면을 함께 봐야 하면 ego-browser를 쓴다. | 1 |
