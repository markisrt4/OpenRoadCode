# Headless native validation

The map renderer component project is the first native validation target.
It does not require MapLibre, a graphical display, or Raspberry Pi hardware.

The baseline workflow builds the existing component project with GCC and
Clang and runs its registered CTest tests. Existing Python quality gates
remain unchanged.

The Containerfile extends a certified Forge CI native base. Supply the
approved GHCR image reference including its SHA-256 digest as NATIVE_BASE.
Do not use a mutable tag for production validation.

The mixed-language registry enrollment, native formatting and analysis
baseline, sanitizer certification of ORC itself, and full MapLibre build
remain separate follow-up steps. The baseline is not a substitute for
those gates.
