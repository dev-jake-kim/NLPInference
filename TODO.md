# TODO

## 모델 교체 검토

### Qwen3.6-35B-A3B (MoE)
- **왜**: qwen3:14b 대비 큰 capability, MoE라 추론 속도는 3B 수준, Qwen 계열이라 tool calling 지원
- **T4 적합 양자화**: IQ3_S (~14GB) 또는 IQ3_XXS (~13.6GB)
- **방법**: `unsloth/Qwen3.6-35B-A3B-GGUF`에서 GGUF 다운로드 → qwen3 Modelfile 템플릿으로 Ollama 등록
- **확인 필요**: 공식 qwen3 채팅 템플릿과 Qwen3.6 호환 여부
- **참고**: Ollama 공식 등재 안 됨 (2026-05-30 기준)

---

## 코드 개선

### 교차 라운드 중복 도구 호출 방지 (P1)
- `chain.py` `_build_system`에서 직전 라운드만 추적하는 문제
- `all_tool_calls`의 `(tool_name, repr(args))` 해시를 누적해 전 라운드 호출 이력 표시
- 참고: `docs/test-analysis-2026-05-30.md` TC10

### fetch_cnu_page 미호출 + 연락처 환각 방지 (P2)
- URL 조회 후 페이지 내용 확인 없이 답변 생성 → 가짜 연락처 생성
- 시스템 프롬프트에 규칙 추가: "lookup_cnu_url 성공 → 반드시 fetch_cnu_page 호출"
- 참고: `docs/test-analysis-2026-05-30.md` TC07

### urls.py 데이터 보완 (P3)
- SW중심사업단, 취업지원본부 등 누락 URL 추가
- 참고: `docs/test-analysis-2026-05-30.md` TC09, TC10
