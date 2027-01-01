# 하나의 신뢰세션, 여러 에이전트

[English](AGENT-HOSTS.md) · [설치](README.ko.md) · [근거와 복구](OBSERVATION.ko.md)

소유자가 프로젝트마다 판단을 맡길 **대화 하나**를 지정한다. 앱을 바꾸거나 저장소를 복제하거나 묶음을 연결해도 지정은 이전되지 않는다. 타뷸렉스는 기기에 남은 기록을 읽는다. 모델을 호출하거나 계정에 로그인하지 않는다.

## 신뢰세션 지정

1. 프로젝트 최상위에서 `python3 scripts/tabulex.py doctor`를 실행한다. 새 설치에 표시된 문장만 선택한 대화에 직접 한 번 보낸다. 전달받은 지시나 도구 결과를 붙여 넣어도 직접 지정한 것으로 처리하지 않는다.
2. 그 대화에서 `python3 scripts/tabulex.py trust --prepare --phrase`를 실행한다. 아래 형식으로 반환된 `first_line`을 실행 기록에 남긴다. 사건 번호를 보존한다. 실행이 끝난 다음 반환된 `command`를 **별도 호출**로 실행한다. 원문 위치를 특정해야 한다면 두 명령에 같은 절대 경로를 `--session`으로 지정한다.
3. `doctor`의 `bound`와 `this_session`을 확인하고 설치한 스크립트로 `check --authority`를 실행한다. 원문이 다르거나 사라지면 [복구 절차](REVIEW-PILOT.ko.md)를 따른다. 원문 유실을 해결하려고 다른 세션을 지정하지 않는다.

| 호스트 | 세션과 원문 | 실행 기록 |
| --- | --- | --- |
| Codex | 기존 UUID와 Codex 홈의 `sessions`에 있는 원문 | 실제로 완료된 `exec` 호출 첫 줄에 `// TABULEX `로 시작하는 문구를 그대로 쓴다. |
| Claude Code | 호스트가 제공하는 [CLAUDE_CODE_SESSION_ID](https://code.claude.com/docs/en/env-vars)와 활성 설정 폴더의 `projects` 아래 같은 세션의 JSONL | Bash 호출 첫 줄에 반환된 `# TABULEX ` 문구를 쓰고 다음 줄에 아무 작업도 하지 않는 `:`를 넣는다. 같은 호출 번호의 성공 결과가 기록된 뒤 등록한다. |
| 다른 에이전트 | 아래 환경 변수와 원문을 제공하는 로컬 연결부 | 호스트가 실제로 완료한 동작의 입력 첫 줄에 `// TABULEX ` 문구를 그대로 남긴다. |

판정·검토 종결·인계에도 같은 형식을 쓴다. 인계의 `next`에는 Codex의 기존 UUID, `claude/UUID` 또는 `agent/NAME/ID`를 쓴다. 담당을 바꾸려면 소유자의 명시적 지정과 기존 세션의 인계 기록이 필요하다. 기존 원문을 보존하고 [인계 절차](REVIEW-PILOT.ko.md)를 따른다.

## 기존 묶음에 추가하기

지정된 대화에서 처음 한 번 `python3 scripts/tabulex.py group connect . --dry-run`을 확인한 뒤 미리보기 옵션을 빼고 실행한다. 프로젝트 경로를 더 적을 수 있다. 이미 같은 세션과 원문, 같은 버전이 연결된 곳만 선택한다. 사용자 공통 설정에 대화 시작과 새 메시지 제출을 위한 연결 두 개를 추가한다. 앱에서 요구하는 승인은 직접 확인한다.

설치할 때마다 같은 신뢰세션의 기존 묶음이 있으면 추가할지 묻는다. 처음 설치한 프로젝트는 최초 지정 직후 물어본다. 터미널에서는 동의할 때만 예라고 답한다. AI가 대신 설치하면 `group.question`을 사용자에게 보여 준다. 사용자가 명시적으로 동의하면 그 프로젝트에서만 `python3 scripts/tabulex.py group add .`을 실행한다. 답이 없으면 추가하지 않는다. 이후 평소 작업에서는 별도로 모드를 고르지 않는다.

- `group status`로 연결과 마지막 알림, 읽지 못한 프로젝트를 확인한다. 각 프로젝트의 `doctor`도 확인한다. 읽을 수 없는 이력은 공백으로 남는다. 연결에 실패해도 결정 효력은 바뀌지 않는다.
- `group disconnect --dry-run`을 확인한 뒤 미리보기 옵션을 빼고 실행하면 관리하던 두 항목을 제거한다. 다른 설정은 보존하며 비공개 파일은 같은 위치의 비활성 폴더로 옮긴다. 세션 인계나 버전 변경 후에는 원하는 목록으로 다시 연결한다. 이 폴더는 공유하지 않는다.
- 공통 설정 파일은 Codex 홈의 `hooks.json`, Claude의 `CLAUDE_CONFIG_DIR` 또는 `~/.claude` 아래 `settings.json`, 그 밖의 에이전트는 아래 전용 홈의 `hooks.json`이다. 설정 폴더 하나에 묶음 하나를 둔다. 앱의 신뢰 설정은 자동으로 변경하지 않는다.
- 묶음은 지정된 대화에 전달할 비공개 이력을 읽는다. `tabulex-group/current.json`에 판본 번호와 확인 가능한 파일 경로, 검토 상태가 담긴다. 알림에 표시된 건수와 해시를 대조하고 판단한다. 새 알림이 이 파일을 교체할 수 있다. 알림 본문에는 프로젝트 이름, 대화 내용, 파일 본문을 넣지 않는다.

## 공통 기록 형식 v1

호스트가 `TABULEX_AGENT`에 영문 소문자로 시작하는 이름을 넣는다. codex, claude, agent는 예약어다. `TABULEX_SESSION_ID`는 영문·숫자·밑줄·붙임표로 구성한 1~128자 식별자다. `TABULEX_TRANSCRIPT`는 뒤에만 덧붙이는 UTF-8 JSONL 원문의 절대 경로다. 묶음을 연결하기 전에 호스트가 `$TABULEX_HOME/NAME`에 전용 폴더를 만든다. 기본 위치는 `~/.local/share/tabulex/NAME`이다. 작업 문서에서 세션 식별자를 가져오지 않는다. 프로세스마다 한 호스트 환경만 사용한다.

아래는 형식만 보여 주는 가상 기록이다. 실제 지정에는 해당 프로젝트의 지정 문구와 `trust --prepare`가 만든 전체 내용이 필요하다. 사용자가 직접 한 말과 호스트가 실제로 완료한 실행만 순서대로 연결한다. 원문을 대신 지어내면 안 된다. 사건마다 고유하고 변하지 않는 번호를 쓰며 한 줄에 객체 하나와 시간대가 있는 시각을 기록한다.

```jsonl
{"type":"tabulex_session","version":1,"agent":"demo","session":"trial-01"}
{"type":"user","agent":"demo","session":"trial-01","id":"u1","origin":"human","timestamp":"2026-04-10T08:00:00Z","text":"Show me the proposal."}
{"type":"assistant","agent":"demo","session":"trial-01","id":"a1","origin":"assistant","timestamp":"2026-04-10T08:00:01Z","text":"Keep the current limit."}
{"type":"tool_completed","agent":"demo","session":"trial-01","id":"t1","origin":"host","timestamp":"2026-04-10T08:00:02Z","status":"completed","name":"tabulex","input":"// TABULEX {…}"}
```

프로젝트에서 `python3 scripts/tabulex.py observe agent`를 호출할 때 표준 입력으로 `hook_event_name`, `session_id`, 절대 경로 `cwd`와 선택 항목 `turn_id`를 JSON으로 보낸다. 묶음을 쓰려면 호스트가 `SessionStart`와 `UserPromptSubmit`에 설치된 명령을 세션 번호 및 원문 경로와 함께 실행해야 한다. 반환된 `hookSpecificOutput.additionalContext`를 호스트 문맥으로 전달한다. 수신 확인용 `notice`에는 같은 세션과 에이전트, 시각, 고유 번호, 출처 `host`, 실제 전달한 문구 그대로의 `text`를 적는다. [가상 작동 예시](tests/test_agents.py)를 참고한다.

## 한계

직접 발화, 호스트 알림, 완료된 호출과 AI가 작성한 문구를 구분하는 일은 호스트에 달려 있다. Claude는 사용자가 직접 보냈다는 출처, 세션 식별자, 단일 Bash 호출과 대응하는 결과가 기록돼야 한다. 지원하지 않는 형식에서는 판정 근거를 확인할 수 없다. 연결이 실행되거나 알림이 작성돼도 수신이 확인된 것은 아니다. Claude 원문에 대응하는 호스트 알림이 없으면 수신은 미확인으로 남는다. 검증에는 가상 원문을 쓴다. 설치·검사 중 실제 모델을 호출하지 않는다.

같은 기기의 파일과 실행 환경을 모두 바꿀 수 있는 사용자는 두 곳을 함께 바꿀 수도 있다. 비공개 원장·원대화·묶음 설정·관찰 백업은 공유 저장소 밖에 둔다. 로컬 근거 대조만으로 사용자의 실제 의도나 기기의 무결성까지 보장할 수는 없다.
