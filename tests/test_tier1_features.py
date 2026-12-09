"""Tier 1: Feature Coverage (45 isolated happy-path tests across F1–F16).

Strictly opaque-box tests interacting only through rendered DOM, documented
selectors (PROJECT.md § Interface Contracts), file uploads, clicks/keys,
localStorage/IndexedDB, and navigator.serviceWorker.
"""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path
from typing import Callable

from harness import (
    CANONICAL_ERROR_TAGS,
    CANONICAL_FAMILIES,
    CANONICAL_LEVELS,
    CANONICAL_TARGETS,
    CLOSING_TAB1,
    CLOSING_TAB3,
    CLOSING_TAB5,
    IMPERIAL_4_FAMILIES,
    LEGACY_ERROR_TAGS,
    REPO_ROOT,
    TestEnv,
    boot_with_synthetic,
    fixture_path,
    get_ai_prompt_text,
    get_available_levels,
    get_available_loop_targets,
    get_available_verb_families,
    get_ext_badge_text,
    load_fixture_json,
    open_ai_panel,
    open_app,
    parse_ext_badge_counts,
    paste_ai_pack,
    read_local_state,
    select_ai_prompt_type,
    select_loop_focus,
    select_loop_level,
    select_loop_mode,
    select_loop_size,
    select_loop_target,
    select_verb_family,
    start_loop_session,
    switch_tab,
    temp_json_file,
    upload_ai_pack,
    upload_bundle,
    write_local_state,
)


def _complete_flash_round(page, grade_btn_id: str = "#lfGradeOk", max_cards: int = 40) -> int:
    """Reveal and grade flashcard items until the current round transitions."""
    count = 0
    for _ in range(max_cards):
        if page.locator("#lfRevealBtn").count() > 0 and page.locator("#lfRevealBtn").is_visible():
            page.locator("#lfRevealBtn").click()
            page.locator(grade_btn_id).wait_for(state="visible")
            page.locator(grade_btn_id).click()
            count += 1
            page.wait_for_timeout(40)
        else:
            break
    return count


def _complete_mcq_round(page, choice_idx: int = 0, max_cards: int = 40) -> int:
    """Answer MCQ cards until the MCQ round ends."""
    count = 0
    for _ in range(max_cards):
        grid = page.locator("#mcqChoicesGrid")
        if grid.count() > 0 and grid.is_visible():
            btns = grid.locator("button[data-cidx]")
            assert btns.count() == 4, f"Expected 4 MCQ choices, found {btns.count()}"
            btns.nth(choice_idx).click()
            page.locator("#mcqNextBtn").wait_for(state="visible")
            page.locator("#mcqNextBtn").click()
            count += 1
            page.wait_for_timeout(40)
        else:
            break
    return count


# ===========================================================================
# Group A: Onboarding, BYO Privacy & Service Worker (T1-01..T1-04, T1-44..T1-45)
# ===========================================================================


def test_T1_01_onboarding_empty_state_byo(env: TestEnv) -> None:
    """Empty onboarding screen renders cleanly with zero embedded words and zero errors."""
    with env.new_session() as s:
        open_app(s.page, s.base_url)
        assert s.page.locator("#onboardingScreen").is_visible(), "Onboarding screen should be visible on first boot"
        assert not s.page.locator("#appMain").is_visible(), "#appMain must remain hidden before BYO bundle upload"
        html_src = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
        assert "const EMBEDDED_BUNDLE = null;" in html_src, "BYO violation: EMBEDDED_BUNDLE must be null"
        s.assert_no_errors()


def test_T1_02_byo_bundle_upload_boots_app(env: TestEnv) -> None:
    """Uploading synthetic BYO bundle hides onboarding and renders Study dashboard."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        assert not s.page.locator("#onboardingScreen").is_visible()
        assert s.page.locator("#appMain").is_visible()
        assert s.page.locator("#tab-study.active").is_visible()
        due_text = s.page.locator("#statDue").inner_text().strip()
        assert due_text.isdigit(), f"Expected numeric due count, got {due_text!r}"
        s.assert_no_errors()


def test_T1_03_bundle_persists_across_reload(env: TestEnv) -> None:
    """Reloading the page restores the BYO bundle via IndexedDB without showing onboarding."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        assert not s.page.locator("#onboardingScreen").is_visible(), (
            "Onboarding re-appeared after reload; IndexedDB/localStorage bundle persistence failed"
        )
        s.assert_no_errors()


def test_T1_04_service_worker_registers_cleanly(env: TestEnv) -> None:
    """sw.js exists in repo root and registers cleanly as a Service Worker on 127.0.0.1 (B3)."""
    sw_file = REPO_ROOT / "sw.js"
    assert sw_file.exists(), "Contract/B3 violation: sw.js does not exist in repo root"
    with env.new_session() as s:
        open_app(s.page, s.base_url)
        sw_info = s.page.evaluate(
            """async () => {
                if (!('serviceWorker' in navigator)) return { supported: false };
                const reg = await Promise.race([
                    navigator.serviceWorker.ready,
                    new Promise((resolve) => setTimeout(() => resolve(null), 3500))
                ]);
                const regs = await navigator.serviceWorker.getRegistrations();
                return {
                    supported: true,
                    ready: Boolean(reg),
                    count: regs.length,
                    scriptURL: reg && reg.active ? reg.active.scriptURL : (regs[0]?.installing?.scriptURL || regs[0]?.waiting?.scriptURL || regs[0]?.active?.scriptURL || '')
                };
            }"""
        )
        assert sw_info.get("supported"), "Browser lacks serviceWorker support"
        assert sw_info.get("count", 0) >= 1 and "sw.js" in sw_info.get("scriptURL", ""), (
            f"Expected sw.js registration, got {sw_info}"
        )
        s.assert_no_errors()


# ===========================================================================
# Group B: 4-Step Spiral, Single-Focus & Recall-Speed Timing (T1-05..T1-12)
# ===========================================================================


def test_T1_05_spiral_round1_hides_answer_and_hooks_before_reveal(env: TestEnv) -> None:
    """4-Step Spiral Round 1 (en2ja) hides Japanese meaning and 3-axis hooks until reveal."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "spiral")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        card_before = s.page.locator("#loopCardArea").inner_text()
        assert "BASE_KN_" not in card_before and "BASE_MN_" not in card_before, (
            "Memory hooks leaked before reveal (violates Retrieval Practice / Rule 1)"
        )
        assert s.page.locator("#lfGradeOk").count() == 0 or not s.page.locator("#lfGradeOk").is_visible(), (
            "Grade buttons should not be visible before revealing answer"
        )
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfGradeOk").wait_for(state="visible")
        s.assert_no_errors()


def test_T1_06_spiral_completes_all_4_rounds_to_summary(env: TestEnv) -> None:
    """4-Step Spiral progresses cleanly across Round 1 -> Round 2 -> Round 3 -> Round 4 -> Summary."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "spiral")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)

        # Round 1: miss the first card so Round 2 Hook Workshop populates, ace the rest
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfGradeX").click()
        r1_rest = _complete_flash_round(s.page, "#lfGradeOk")
        assert r1_rest >= 1, "Expected multiple cards in Round 1"

        # Round 2: Hook Workshop should appear with #hwInKn / #hwSkipRoundBtn
        s.page.locator("#hwInKn, #hwSkipRoundBtn, #r2SkipBtn").first.wait_for(state="visible")
        if s.page.locator("#hwSkipRoundBtn").is_visible():
            s.page.locator("#hwSkipRoundBtn").click()
        elif s.page.locator("#r2SkipBtn").is_visible():
            s.page.locator("#r2SkipBtn").click()

        # Round 3: ja2en reverse flashcard
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        r3_cnt = _complete_flash_round(s.page, "#lfGradeOk")
        assert r3_cnt >= 1, "Expected >=1 card in Round 3 (ja2en)"

        # Round 4: MCQ
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        r4_cnt = _complete_mcq_round(s.page, choice_idx=0)
        assert r4_cnt >= 1, "Expected >=1 MCQ in Round 4"

        # Summary screen
        s.page.locator("#sumNextSetBtn, #loopRestartBtn").first.wait_for(state="visible")
        summary_txt = s.page.locator("#loopCardArea").inner_text()
        assert "セット完了" in summary_txt or "サマリー" in summary_txt or "平均" in summary_txt, (
            f"Expected summary screen after Round 4, got: {summary_txt[:200]}"
        )
        s.assert_no_errors()


def test_T1_07_single_focus_en2ja_and_ja2en(env: TestEnv) -> None:
    """Single-Focus modes en2ja and ja2en launch and complete cleanly to summary."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_size(s.page, 10)

        for fmt in ("en2ja", "ja2en"):
            select_loop_focus(s.page, fmt)
            start_loop_session(s.page)
            s.page.locator("#lfRevealBtn").wait_for(state="visible")
            n = _complete_flash_round(s.page, "#lfGradeOk")
            assert n >= 1, f"Single focus {fmt} rendered 0 cards"
            s.page.locator("#sumNextSetBtn, #loopRestartBtn").first.wait_for(state="visible")
            # Return to waiting state for next focus mode
            s.page.locator("#loopStartBtn, #sumNextSetBtn").first.wait_for(state="visible")
            select_loop_mode(s.page, "single")
        s.assert_no_errors()


def test_T1_08_single_focus_mcq_and_workshop(env: TestEnv) -> None:
    """Single-Focus modes mcq and workshop launch and complete cleanly."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_size(s.page, 10)

        # MCQ single focus
        select_loop_focus(s.page, "mcq")
        start_loop_session(s.page)
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        n = _complete_mcq_round(s.page, choice_idx=0)
        assert n >= 1, "Single focus MCQ rendered 0 questions"
        s.page.locator("#sumNextSetBtn, #loopRestartBtn").first.wait_for(state="visible")

        # Workshop single focus
        select_loop_focus(s.page, "workshop")
        start_loop_session(s.page)
        s.page.locator("#hwInKn").wait_for(state="visible")
        s.page.locator("#hwSkipRoundBtn").click()
        s.assert_no_errors()


def test_T1_09_recall_timer_measures_positive_latency(env: TestEnv) -> None:
    """Recall timer measures positive latency (ms) and persists it in latLog."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "en2ja")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        s.page.wait_for_timeout(180)
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfGradeOk").wait_for(state="visible")
        card_txt = s.page.locator("#loopCardArea").inner_text()
        assert re.search(r"\d+\.\d+s", card_txt), f"Expected measured seconds readout after reveal, got: {card_txt[:200]}"
        s.page.locator("#lfGradeOk").click()
        st = read_local_state(s.page)
        lat_entries = [e for logs in st.get("latLog", {}).values() for e in logs]
        assert len(lat_entries) >= 1 and lat_entries[-1]["ms"] >= 100, (
            f"Expected positive measured ms in latLog, got {lat_entries}"
        )
        s.assert_no_errors()


def test_T1_10_timer_off_allows_fast_clear_and_skips_round2_without_fake_ms(env: TestEnv) -> None:
    """Timer-OFF allows Round 1 all-OK to skip Round 2 without logging fake latency ms (B1)."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "spiral")
        select_loop_size(s.page, 10)
        # Uncheck timer
        chk = s.page.locator("#loopTimerChk")
        chk.wait_for(state="visible")
        if chk.is_checked():
            chk.uncheck()
        assert not chk.is_checked()
        start_loop_session(s.page)

        # Complete all Round 1 cards with OK
        n = _complete_flash_round(s.page, "#lfGradeOk")
        assert n >= 1

        # B1 assertion: Round 2 must offer skip / zero weak words, NOT populate all cards as weak!
        # And latLog must NOT contain fake latency entries recorded while timer was OFF.
        st = read_local_state(s.page)
        lat_entries = [e for logs in st.get("latLog", {}).values() for e in logs]
        assert len(lat_entries) == 0, (
            f"B1 violation: Timer-OFF logged {len(lat_entries)} fake latency entries: {lat_entries[:3]}"
        )
        # Verify Round 2 skip screen (r2SkipBtn) OR already skipped directly to Round 3 (lfRevealBtn)
        is_skip_or_r3 = (
            s.page.locator("#r2SkipBtn").is_visible()
            or (s.page.locator("#lfRevealBtn").is_visible() and not s.page.locator("#hwInKn").is_visible())
        )
        assert is_skip_or_r3, (
            "B1 violation: Timer-OFF Round 1 all-OK pushed cards into Round 2 Hook Workshop instead of skipping Round 2"
        )
        s.assert_no_errors()


def test_T1_11_custom_latency_threshold_modal_persists(env: TestEnv) -> None:
    """Custom latency thresholds saved via #loopThresholdBtn persist across reload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        s.page.locator("#loopThresholdBtn").click()
        s.page.locator("#thEnFast").wait_for(state="visible")
        s.page.locator("#thEnFast").fill("1.4")
        s.page.locator("#thEnPass").fill("2.8")
        s.page.locator("#thSaveBtn").click()

        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        switch_tab(s.page, "loop")
        s.page.locator("#loopThresholdBtn").click()
        s.page.locator("#thEnFast").wait_for(state="visible")
        assert float(s.page.locator("#thEnFast").input_value()) == 1.4
        assert float(s.page.locator("#thEnPass").input_value()) == 2.8
        s.assert_no_errors()


def test_T1_12_recall_automaticity_slow_classification(env: TestEnv) -> None:
    """Recall latency exceeding pass threshold triggers slow classification and warning."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        # Set very tight pass threshold (0.3s) so test runs fast without sleeping seconds
        s.page.locator("#loopThresholdBtn").click()
        s.page.locator("#thEnFast").fill("0.1")
        s.page.locator("#thEnPass").fill("0.2")
        s.page.locator("#thSaveBtn").click()

        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "en2ja")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        s.page.wait_for_timeout(320)
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfGradeOk").click()

        st = read_local_state(s.page)
        slow_tagged = [wid for wid, tags in st.get("errTags", {}).items() if "slow" in tags]
        assert len(slow_tagged) >= 1, (
            f"Expected slow latency above 0.2s pass threshold to tag 'slow', errTags={st.get('errTags')}"
        )
        s.assert_no_errors()


# ===========================================================================
# Group C: 3-Axis Memory Hooks (T1-13..T1-16)
# ===========================================================================


def test_T1_13_revealed_card_shows_all_3_hook_axes(env: TestEnv) -> None:
    """Revealed card renders all 3 memory hook axes (kn, mp+et, mn) plus co & cf."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "explorer")
        s.page.locator("#searchInput").fill("discuss")
        s.page.wait_for_timeout(150)
        s.page.locator("#wordList .word-row").first.click()
        s.page.locator("#modalBackdrop.open").wait_for(state="visible")
        modal_txt = s.page.locator("#modalContent").inner_text()
        assert "BASE_KN_DISCUSS" in modal_txt or "BASE_KN_DISCUSS" in s.page.locator("#mHkKn").input_value()
        assert "BASE_ET_DISCUSS" in modal_txt or "BASE_ET_DISCUSS" in s.page.locator("#mHkEt").input_value()
        assert "BASE_MN_DISCUSS" in modal_txt or "BASE_MN_DISCUSS" in s.page.locator("#mHkMn").input_value()
        assert "BASE_CO_DISCUSS" in modal_txt
        assert "dis-" in modal_txt and "cuss" in modal_txt
        assert "talk about" in modal_txt
        s.assert_no_errors()


def test_T1_14_hooks_strictly_hidden_before_reveal_in_study(env: TestEnv) -> None:
    """3-axis memory hooks are strictly hidden before reveal in Study tab."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        # Start study session
        if s.page.locator("#startSessionBtn").is_visible():
            s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        pre_txt = s.page.locator("#studyCardArea").inner_text()
        assert "BASE_KN_" not in pre_txt and "BASE_ET_" not in pre_txt and "BASE_MN_" not in pre_txt, (
            "3-axis hooks appeared prior to reveal in Study tab!"
        )
        s.assert_no_errors()


def test_T1_15_user_hook_edit_persists_across_reload(env: TestEnv) -> None:
    """Editing 3-axis personal hooks in Hook Workshop persists across page reload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "workshop")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)
        s.page.locator("#hwInKn").wait_for(state="visible")
        s.page.locator("#hwInKn").fill("USER_CUSTOM_KN_999")
        s.page.locator("#hwInEt").fill("USER_CUSTOM_ET_999")
        s.page.locator("#hwInMn").fill("USER_CUSTOM_MN_999")
        # Wait for debounce + save
        s.page.wait_for_timeout(450)

        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        st = read_local_state(s.page)
        all_user_hooks = json.dumps(st.get("userHooks", {}), ensure_ascii=False)
        assert "USER_CUSTOM_KN_999" in all_user_hooks
        assert "USER_CUSTOM_ET_999" in all_user_hooks
        assert "USER_CUSTOM_MN_999" in all_user_hooks
        s.assert_no_errors()


def test_T1_16_ai_hooks_override_base_bundle_hooks(env: TestEnv) -> None:
    """Imported AI hooks (extPack.hooks) override base bundle hooks (w.hk) when no user hook exists."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))

        switch_tab(s.page, "explorer")
        s.page.locator("#searchInput").fill("discuss")
        s.page.wait_for_timeout(150)
        s.page.locator("#wordList .word-row").first.click()
        s.page.locator("#modalBackdrop.open").wait_for(state="visible")
        modal_txt = s.page.locator("#modalContent").inner_text()
        assert "AI_CO_DISCUSS" in modal_txt or "AI_KN_DISCUSS" in modal_txt, (
            f"Expected imported AI hook for discuss to override base hook; modal had: {modal_txt[:300]}"
        )
        assert "BASE_CO_DISCUSS" not in modal_txt, "Base hook should be overridden by AI hook"
        s.assert_no_errors()


# ===========================================================================
# Group D: 9 StudySapuri + 4 旧帝大 Families, Level Filter & Badges (T1-17..T1-26)
# ===========================================================================


def test_T1_17_verb_family_selector_has_all_13_canonical_families(env: TestEnv) -> None:
    """#loopVerbFamilySel offers 'all' plus all 13 canonical families (9 StudySapuri + 4 旧帝大)."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        avail = get_available_verb_families(s.page)
        missing = [f for f in ["all", *CANONICAL_FAMILIES] if f not in avail]
        assert not missing, (
            f"Contract violation: missing canonical families in #loopVerbFamilySel: {missing} (available: {avail})"
        )
        s.assert_no_errors()


def test_T1_18_transitive_trap_includes_empty_pt_verbs(env: TestEnv) -> None:
    """Filtering by transitive_trap includes VT_TRAP_MAP verbs even when w.pt is empty (B4)."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_target(s.page, "verb_family")
        select_verb_family(s.page, "transitive_trap")
        # synthetic_bundle has discuss (pt), approach (pt=[]), resemble (pt=[]), survive (pt=[]), reach (pt=[])
        # So filtering by transitive_trap must yield >= 4 words (not just 1!)
        card_txt = s.page.locator("#loopCardArea").inner_text()
        m = re.search(r"(\d+)\s*語", card_txt)
        assert m, f"Expected candidate count in waiting card, got: {card_txt[:200]}"
        count = int(m.group(1))
        assert count >= 4, (
            f"B4 violation: transitive_trap only matched {count} words; empty-pt VT trap verbs (approach/resemble/survive/reach) were dropped!"
        )
        s.assert_no_errors()


def test_T1_19_imperial_4_categories_filter_imported_questions(env: TestEnv) -> None:
    """Filtering by each of the 4 旧帝大 categories surfaces matching imported questions."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        select_loop_target(s.page, "verb_family")

        for fam in IMPERIAL_4_FAMILIES:
            select_verb_family(s.page, fam)
            start_loop_session(s.page)
            s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
            badge = s.page.locator("[data-testid='mcq-family-badge']")
            assert badge.count() >= 1 and badge.first.is_visible(), (
                f"Expected data-testid='mcq-family-badge' for category {fam}"
            )
            # Pause/return to waiting screen
            s.page.locator("#mcqPauseBtn").click()
        s.assert_no_errors()


def test_T1_20_loop_level_selector_contract(env: TestEnv) -> None:
    """#loopLevelSel exists and offers 'all', 'common', 'march', 'national'."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        avail = get_available_levels(s.page)
        for lvl in CANONICAL_LEVELS:
            assert lvl in avail, f"Missing level '{lvl}' in #loopLevelSel (available: {avail})"
        s.assert_no_errors()


def test_T1_21_loop_target_selector_includes_ext_cloze(env: TestEnv) -> None:
    """#loopTargetSel / target bar includes all 5 required targets including 'ext_cloze'."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        avail = get_available_loop_targets(s.page)
        missing = [t for t in CANONICAL_TARGETS if t not in avail]
        assert not missing, f"Contract violation: missing loop targets {missing} (available: {avail})"
        s.assert_no_errors()


def test_T1_22_ext_cloze_national_delivers_only_national_questions(env: TestEnv) -> None:
    """Selecting ext_cloze + national delivers strictly level==='national' MCQs including unmarked Stage 3–5 words."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        pack = load_fixture_json("synthetic_ai_pack.json")
        national_stems = {c["stem"].split("(")[0].strip()[:24] for c in pack["cloze"] if c["level"] == "national"}

        select_loop_target(s.page, "ext_cloze")
        select_loop_level(s.page, "national")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        select_loop_size(s.page, 10)
        start_loop_session(s.page)

        seen = 0
        for _ in range(25):
            if not s.page.locator("#mcqChoicesGrid").is_visible():
                break
            card_txt = s.page.locator("#loopCardArea").inner_text()
            lvl_badge = s.page.locator("[data-testid='mcq-level-badge']")
            assert lvl_badge.count() >= 1, "Missing data-testid='mcq-level-badge' on MCQ card"
            badge_txt = lvl_badge.first.inner_text()
            assert any(k in badge_txt for k in ("旧帝", "国立", "national", "National")), (
                f"Expected national level badge, got {badge_txt!r}"
            )
            assert any(stem_prefix in card_txt for stem_prefix in national_stems), (
                f"Non-national stem rendered under national filter: {card_txt[:180]}"
            )
            if s.page.locator("[data-testid='mcq-retry-badge']").count() == 0:
                seen += 1
            s.page.locator("#mcqChoicesGrid button[data-cidx]").first.click()
            s.page.locator("#mcqNextBtn").click()
        assert seen == 9, f"Expected all 9 synthetic national MCQs (incl. Stage 3-5 unmarked), got {seen}"
        s.assert_no_errors()


def test_T1_23_mcq_level_and_family_badges_render(env: TestEnv) -> None:
    """MCQ cards render both data-testid='mcq-level-badge' and data-testid='mcq-family-badge'."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "ext_cloze")
        select_loop_level(s.page, "all")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        start_loop_session(s.page)
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        lvl_badge = s.page.locator("[data-testid='mcq-level-badge']")
        fam_badge = s.page.locator("[data-testid='mcq-family-badge']")
        assert lvl_badge.count() >= 1 and lvl_badge.first.is_visible(), "Missing mcq-level-badge"
        assert fam_badge.count() >= 1 and fam_badge.first.is_visible(), "Missing mcq-family-badge"
        assert len(lvl_badge.first.inner_text().strip()) > 0
        assert len(fam_badge.first.inner_text().strip()) > 0
        s.assert_no_errors()


def test_T1_24_vocab_confusable_and_stage5_not_misclassified_as_prep_pattern(env: TestEnv) -> None:
    """Missing a vocab_confusable or stage5_polysemy MCQ must NOT misclassify as prep_pattern (B4)."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "verb_family")
        select_verb_family(s.page, "vocab_confusable")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        start_loop_session(s.page)
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        # Deliberately choose wrong answer (in synthetic_ai_pack, answer is always index 0, so pick index 1)
        # Note: choices might be shuffled; pick a choice whose text != "reminds"
        btns = s.page.locator("#mcqChoicesGrid button[data-cidx]")
        clicked_wrong = False
        for i in range(btns.count()):
            if "reminds" not in btns.nth(i).inner_text().lower():
                btns.nth(i).click()
                clicked_wrong = True
                break
        assert clicked_wrong
        s.page.locator("#mcqNextBtn").wait_for(state="visible")
        st = read_local_state(s.page)
        tags = st.get("errTags", {}).get("SYN-S2-20", [])
        assert "prep_pattern" not in tags, (
            f"B4 violation: vocab_confusable MCQ miss was misclassified as 'prep_pattern': {tags}"
        )
        assert any(t in tags for t in ("confusable", "confusion")), (
            f"Expected confusable/confusion tag on vocab_confusable miss, got {tags}"
        )
        s.assert_no_errors()


def test_T1_25_common_and_march_level_filters(env: TestEnv) -> None:
    """Filtering by 'common' and 'march' returns exact corresponding subsets."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "ext_cloze")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")

        for lvl, expected_count in (("common", 4), ("march", 5)):
            select_loop_level(s.page, lvl)
            start_loop_session(s.page)
            seen = 0
            for _ in range(25):
                grid = s.page.locator("#mcqChoicesGrid")
                if grid.count() == 0 or not grid.is_visible():
                    break
                if s.page.locator("[data-testid='mcq-retry-badge']").count() == 0:
                    seen += 1
                btns = grid.locator("button[data-cidx]")
                assert btns.count() == 4, f"Expected 4 MCQ choices, found {btns.count()}"
                btns.nth(0).click()
                s.page.locator("#mcqNextBtn").wait_for(state="visible")
                s.page.locator("#mcqNextBtn").click()
                s.page.wait_for_timeout(40)
            assert seen == expected_count, f"Expected {expected_count} questions for level={lvl}, got {seen}"
        s.assert_no_errors()


def test_T1_26_mcq_displays_why_and_trap_after_choice(env: TestEnv) -> None:
    """Answering an imported MCQ renders explanation (why) and warning trap (⚠️)."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "ext_cloze")
        select_loop_level(s.page, "national")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        start_loop_session(s.page)
        s.page.locator("#mcqChoicesGrid button[data-cidx]").first.click()
        fb = s.page.locator("#mcqFeedbackArea")
        fb.wait_for(state="visible")
        fb_txt = fb.inner_text()
        assert "⚠️" in fb_txt, f"Expected ⚠️ trap warning in MCQ feedback, got: {fb_txt[:200]}"
        assert len(fb_txt) > 30
        s.assert_no_errors()


# ===========================================================================
# Group E: 6-Category Error Tagging & Diagnostics (T1-27..T1-30)
# ===========================================================================


def test_T1_27_six_canonical_error_tag_buttons_exist(env: TestEnv) -> None:
    """All 6 canonical error tag buttons (data-errtag=...) are present & selectable after reveal/answer."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "en2ja")
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfGradeOk").wait_for(state="visible")
        missing = [
            tag
            for tag in CANONICAL_ERROR_TAGS
            if s.page.locator(f"[data-errtag='{tag}']").count() == 0
        ]
        assert not missing, (
            f"Contract violation (F6): missing canonical 6-category error tag buttons: {missing}"
        )
        s.assert_no_errors()


def test_T1_28_selected_error_tags_persist_across_reload(env: TestEnv) -> None:
    """Selecting canonical error tags persists them in state across page reload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "en2ja")
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").click()
        btn = s.page.locator("[data-errtag='misunderstanding']")
        assert btn.count() >= 1, "Contract violation (F6): missing [data-errtag='misunderstanding'] button"
        btn.first.click()
        s.page.locator("#lfGradeX").click()

        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        st = read_local_state(s.page)
        all_tags = [t for tags in st.get("errTags", {}).values() for t in tags]
        assert "misunderstanding" in all_tags, (
            f"Expected 'misunderstanding' to persist in errTags after reload, got {st.get('errTags')}"
        )
        s.assert_no_errors()


def test_T1_29_weakness_diagnostics_and_err_reason_filter(env: TestEnv) -> None:
    """err_reason target mode filters words by selected canonical error tag."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        # Seed a canonical tag via localStorage
        st = read_local_state(s.page)
        st.setdefault("errTags", {})["SYN-S1-01"] = ["order_error"]
        write_local_state(s.page, st)
        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")

        switch_tab(s.page, "loop")
        select_loop_target(s.page, "err_reason")
        sub = s.page.locator("#loopSubFilterArea")
        sub.wait_for(state="visible")
        # Must expose order_error filter button or option
        order_btn = sub.locator("[data-ef='order_error'], [data-errtag='order_error'], option[value='order_error']")
        assert order_btn.count() >= 1, (
            f"Contract violation (F6): canonical tag 'order_error' missing from err_reason filter UI: {sub.inner_text()[:200]}"
        )
        if order_btn.first.evaluate("el => el.tagName") == "OPTION":
            sub.locator("select").first.select_option("order_error")
        else:
            order_btn.first.click()
        card_txt = s.page.locator("#loopCardArea").inner_text()
        assert "1語" in card_txt or "1 語" in card_txt or "discuss" in card_txt, (
            f"Expected 1 matched word for order_error filter, got: {card_txt[:200]}"
        )
        s.assert_no_errors()


def test_T1_30_legacy_error_tags_remain_readable(env: TestEnv) -> None:
    """Pre-seeded legacy error tags (prep_pattern, confusable, slow, unlearned) load without crashing."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        st = read_local_state(s.page)
        st["errTags"] = {
            "SYN-S1-01": ["prep_pattern"],
            "SYN-S1-02": ["confusable"],
            "SYN-S1-03": ["slow"],
            "SYN-S1-04": ["unlearned"],
        }
        write_local_state(s.page, st)
        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")

        switch_tab(s.page, "loop")
        select_loop_target(s.page, "err_reason")
        s.page.locator("#loopStartBtn").wait_for(state="visible")
        st_after = read_local_state(s.page)
        # Ensure legacy tags were preserved or cleanly migrated without data loss
        total_tagged = sum(1 for v in st_after.get("errTags", {}).values() if v)
        assert total_tagged >= 4, f"Legacy error tags lost after reload: {st_after.get('errTags')}"
        s.assert_no_errors()


# ===========================================================================
# Group F: Kioku-hakase AI Prompts & JSON Pack Import/Export (T1-31..T1-38)
# ===========================================================================


def test_T1_31_kioku_hakase_tab1_mistake_review_prompt(env: TestEnv) -> None:
    """Tab 1 (mistake_review) prompt includes 6 categories, 8 initial items, 5 post-answer items, no-leak rule & exact closing."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_ai_prompt_type(s.page, "mistake_review")
        txt = get_ai_prompt_text(s.page)
        assert CLOSING_TAB1 in txt, f"Missing exact Tab 1 canonical closing phrase: {CLOSING_TAB1}"
        for kw in ("知識不足", "理解のズレ", "読み間違い", "ケアレスミス", "混同", "順番"):
            assert kw in txt, f"Tab 1 prompt missing 6-category keyword '{kw}'"
        assert "答え" in txt and ("先出し" in txt or "非表示" in txt or "出さない" in txt), (
            "Tab 1 prompt must enforce Rule 1 (no answer leak before response)"
        )
        s.assert_no_errors()


def test_T1_32_kioku_hakase_tab3_pretest_chat_prompt(env: TestEnv) -> None:
    """Tab 3 (pretest_chat) prompt enforces 3 Qs, 10s/Q, choice+own-words mix, 6 post-answer items, 旧帝大 focus & exact closing."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_ai_prompt_type(s.page, "pretest_chat")
        txt = get_ai_prompt_text(s.page)
        assert CLOSING_TAB3 in txt, f"Missing exact Tab 3 canonical closing phrase: {CLOSING_TAB3}"
        assert "3問" in txt and "10秒" in txt, "Tab 3 prompt must specify 3 Qs and 10 seconds"
        assert "自分の言葉" in txt, "Tab 3 prompt must include own-words explanation mix (not MCQ-only)"
        assert any(k in txt for k in ("旧帝", "難関国立", "国公立")), "Tab 3 prompt must mention 旧帝大 focus"
        # Canonical 6 post-answer items (check for item 5/6 markers like 次に読むべき教材 / 次に使う質問文)
        assert "⑥" in txt or "6." in txt or "6項目" in txt or "次に使う質問" in txt, (
            "Tab 3 prompt must include all 6 post-answer items"
        )
        s.assert_no_errors()


def test_T1_33_kioku_hakase_tab5_teach_chat_prompt(env: TestEnv) -> None:
    """Tab 5 (teach_chat) prompt includes 7 initial items, 4 post-answer items & exact full canonical closing."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_ai_prompt_type(s.page, "teach_chat")
        txt = get_ai_prompt_text(s.page)
        assert CLOSING_TAB5 in txt, (
            f"Missing exact full Tab 5 canonical closing phrase:\nExpected: {CLOSING_TAB5}\nGot tail: {txt[-200:]}"
        )
        assert "⑦" in txt or "7." in txt or "確認問題" in txt, "Tab 5 prompt must include all 7 initial items"
        assert "使うべき知識" in txt or "次に直すポイント" in txt, "Tab 5 prompt must include 4 post-answer items"
        s.assert_no_errors()


def test_T1_34_json_pack_prompt_uses_canonical_schema_and_imperial_focus(env: TestEnv) -> None:
    """JSON Expansion prompt (json_pack) specifies canonical 13 families & common/march/national levels with 旧帝大 focus."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        select_ai_prompt_type(s.page, "json_pack")
        txt = get_ai_prompt_text(s.page)
        for fam in ("transitive_trap", "inanimate_subject", "stage5_polysemy", "stage3_usage", "composition_trap"):
            assert fam in txt, f"json_pack prompt missing canonical family '{fam}'"
        for lvl in ("common", "march", "national"):
            assert lvl in txt, f"json_pack prompt missing canonical level '{lvl}'"
        assert "標準〜難関大" not in txt, "json_pack prompt still contains deprecated freeform level '標準〜難関大'"
        assert any(k in txt for k in ("旧帝", "旧帝国大学")), "json_pack prompt missing 旧帝大 orientation"
        s.assert_no_errors()


def test_T1_35_ai_pack_file_upload_updates_badge_and_persists(env: TestEnv) -> None:
    """Importing synthetic_ai_pack.json via file upload updates badge to exact counts and persists across reload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        badge = upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        hk, cl = parse_ext_badge_counts(badge)
        assert (hk, cl) == (6, 18), f"Expected 6 hooks & 18 cloze, got badge: {badge!r}"

        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        switch_tab(s.page, "loop")
        badge2 = get_ext_badge_text(s.page)
        assert parse_ext_badge_counts(badge2) == (6, 18), (
            f"AI pack did not persist across reload; badge after reload: {badge2!r}"
        )
        s.assert_no_errors()


def test_T1_36_ai_pack_paste_textarea_import(env: TestEnv) -> None:
    """Pasting valid AI pack JSON into textarea merges hooks and cloze cleanly."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        raw = fixture_path("synthetic_ai_pack.json").read_text(encoding="utf-8")
        badge = paste_ai_pack(s.page, raw)
        assert parse_ext_badge_counts(badge) == (6, 18), f"Unexpected counts after paste: {badge!r}"
        s.assert_no_errors()


def test_T1_37_duplicate_reimport_deduplicates_without_inflating_counts(env: TestEnv) -> None:
    """Re-importing the same AI pack deduplicates by id/(wid, stem) without inflating counts."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        raw = fixture_path("synthetic_ai_pack.json").read_text(encoding="utf-8")
        paste_ai_pack(s.page, raw)
        badge_second = paste_ai_pack(s.page, raw)
        assert parse_ext_badge_counts(badge_second) == (6, 18), (
            f"Duplicate re-import inflated counts: {badge_second!r}"
        )
        s.assert_no_errors()


def test_T1_38_ai_pack_export_and_reset_preserves_srs(env: TestEnv) -> None:
    """Exporting and resetting AI pack clears extPack cleanly without corrupting SRS state."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        # Do 1 study review first to establish SRS daily progress
        if s.page.locator("#startSessionBtn").is_visible():
            s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        done_before = int(s.page.locator("#statDone").inner_text().strip())
        assert done_before >= 1

        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        assert parse_ext_badge_counts(get_ext_badge_text(s.page)) == (6, 18)

        # Trigger download export
        with s.page.expect_download() as dl_info:
            s.page.locator("#aiExportExtBtn").click()
        dl_path = dl_info.value.path()
        exported = json.loads(Path(dl_path).read_text(encoding="utf-8"))
        assert len(exported.get("hooks", {})) == 6 and len(exported.get("cloze", [])) == 18

        # Reset AI pack (confirm dialog auto-accepted by harness)
        s.page.locator("#aiResetExtBtn").click()
        s.page.wait_for_timeout(200)
        assert parse_ext_badge_counts(get_ext_badge_text(s.page)) == (0, 0)

        # Verify SRS daily.done is intact
        switch_tab(s.page, "study")
        done_after = int(s.page.locator("#statDone").inner_text().strip())
        assert done_after == done_before, f"Resetting AI pack altered SRS done count: {done_before} -> {done_after}"
        s.assert_no_errors()


# ===========================================================================
# Group G: Existing Tabs Regression Suite & BYO Hygiene (T1-39..T1-45)
# ===========================================================================


def test_T1_39_study_tab_reveal_grade_and_undo(env: TestEnv) -> None:
    """Study tab supports reveal, SRS grading, daily counter increment, and undo."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        if s.page.locator("#startSessionBtn").is_visible():
            s.page.locator("#startSessionBtn").click()
        done0 = int(s.page.locator("#statDone").inner_text().strip())
        s.page.locator("#revealBtn").wait_for(state="visible")
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()

        # Undo via focus bar, then exit focus mode to verify statDone
        assert not s.page.locator("#focusUndoBtn").is_disabled()
        s.page.locator("#focusUndoBtn").click()
        s.page.locator("#focusExitBtn").click()
        done2 = int(s.page.locator("#statDone").inner_text().strip())
        assert done2 == done0, f"Undo should restore daily done to {done0}, got {done2}"
        s.assert_no_errors()


def test_T1_40_pattern_srs_bidirectional_trainer(env: TestEnv) -> None:
    """Unified Pattern SRS mode inside #tab-study reveals and grades both en2ja and ja2en cards."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "study")
        s.page.locator("#modeBar button[data-mode='pquiz']").click()
        for direction in ("en2ja", "ja2en"):
            s.page.locator(f"#pqDirBar button[data-dir='{direction}']").click()
            if s.page.locator("#pqStartBtn").is_visible():
                s.page.locator("#pqStartBtn").click()
            s.page.locator("#pqRevealBtn").wait_for(state="visible")
            s.page.locator("#pqRevealBtn").click()
            s.page.locator("#pqGOk").wait_for(state="visible")
            s.page.locator("#pqGOk").click()
            if s.page.locator("#pqPauseBtn").is_visible():
                s.page.locator("#pqPauseBtn").click()
        s.assert_no_errors()


def test_T1_41_synonyms_tab_renders_synthetic_groups(env: TestEnv) -> None:
    """Synonyms tab renders synthetic synonym groups with nuances, patterns, and search."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "synonyms")
        txt = s.page.locator("#synGroupList").inner_text()
        assert "議論・伝達系の動詞" in txt and "供給・剥奪系の動詞" in txt
        assert "discuss" in txt and "provide" in txt
        s.page.locator("#synSearch").fill("deprive")
        s.page.wait_for_timeout(150)
        filtered = s.page.locator("#synGroupList").inner_text()
        assert "供給・剥奪系の動詞" in filtered and "議論・伝達系の動詞" not in filtered
        s.assert_no_errors()


def test_T1_42_schedule_tab_stage_and_batch_breakdown(env: TestEnv) -> None:
    """Schedule tab displays 7-day forecast and stage/50-word batch breakdown."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "schedule")
        assert s.page.locator("#forecastChart").inner_text().strip() != ""
        s.page.locator("#batchStageFilter").select_option("1")
        s.page.wait_for_timeout(100)
        batch_txt = s.page.locator("#batchGrid").inner_text()
        assert "B0001-0050" in batch_txt or "1" in batch_txt
        s.assert_no_errors()


def test_T1_43_explorer_search_modal_and_wiki_markdown(env: TestEnv) -> None:
    """Explorer searches/opens word detail modal; Wiki tab generates non-empty markdown & backup JSON."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "explorer")
        s.page.locator("#searchInput").fill("prevent")
        s.page.wait_for_timeout(150)
        rows = s.page.locator("#wordList .word-row")
        assert rows.count() >= 1
        rows.first.click()
        s.page.locator("#modalBackdrop.open").wait_for(state="visible")
        assert "prevent" in s.page.locator("#modalContent").inner_text()
        s.page.locator("#mClose").click()

        switch_tab(s.page, "wiki")
        md = s.page.locator("#wikiMdPreview").input_value()
        assert len(md.strip()) > 20, "Expected generated Wiki markdown summary"
        with s.page.expect_download() as dl_info:
            s.page.locator("#exportJsonBtn").click()
        backup = json.loads(Path(dl_info.value.path()).read_text(encoding="utf-8"))
        assert "cards" in backup and "version" in backup
        s.assert_no_errors()


def test_T1_44_repo_byo_hygiene_and_gitignore(env: TestEnv) -> None:
    """Public repo contains zero copyrighted/private JSON packs and .gitignore protects .agents/ & private JSONs."""
    forbidden = [
        REPO_ROOT / "systan_data.json",
        REPO_ROOT / "ext_hooks.json",
        REPO_ROOT / "ext_cloze.json",
        REPO_ROOT / "systan_ai_pack.json",
    ]
    for f in forbidden:
        assert not f.exists(), f"BYO violation: private data file present in repo root: {f}"
    gitignore = REPO_ROOT / ".gitignore"
    assert gitignore.exists(), "Contract/F15 violation: .gitignore is missing from repo root"
    gi_txt = gitignore.read_text(encoding="utf-8")
    assert ".agents" in gi_txt, ".gitignore must ignore .agents/"
    assert any(pat in gi_txt for pat in ("systan_data.json", "systan_ai_pack.json", "*.json", "ext_*.json")), (
        ".gitignore must ignore private JSON data packs"
    )


def test_T1_45_theme_toggle_persists_across_reload(env: TestEnv) -> None:
    """Toggling light/dark theme updates data-theme attribute and persists across reload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        before = s.page.evaluate("() => document.documentElement.getAttribute('data-theme') || 'light'")
        s.page.locator("#themeBtn").click()
        after = s.page.evaluate("() => document.documentElement.getAttribute('data-theme') || 'light'")
        assert after != before, f"Theme did not change on #themeBtn click: {before} -> {after}"
        s.page.reload(wait_until="domcontentloaded")
        s.page.wait_for_selector("#appMain", state="visible")
        reloaded = s.page.evaluate("() => document.documentElement.getAttribute('data-theme') || 'light'")
        assert reloaded == after, f"Theme did not persist across reload: expected {after}, got {reloaded}"
        s.assert_no_errors()


def test_T1_46_quiz_only_focus_tab(env: TestEnv) -> None:
    """Unified quiz-only mode (#quizOnlyModeChk) inside Review & Loop hides patterns/skeletons, folds details, and separate quiz/pquiz nav tabs are removed."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # Separate quiz and pquiz nav tabs must be consolidated into #tab-study
        assert s.page.locator("#mainNav button[data-tab='quiz']").count() == 0
        assert s.page.locator("#mainNav button[data-tab='pquiz']").count() == 0

        # 1. Enable quiz-only mode inside Study tab
        switch_tab(s.page, "study")
        s.page.locator("#quizOnlyModeChk").check()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyCardArea #revealBtn").wait_for(state="visible")
        s.page.locator("#studyCardArea #revealBtn").click()
        s.page.locator("#studyCardArea #answerArea").wait_for(state="visible")

        # Pattern box must be hidden in quiz-only Study mode, and details collapsed by default
        assert s.page.locator("#studyCardArea .pattern-box").count() == 0, "Pattern box should not render in quiz-only Study mode"
        details = s.page.locator("#studyCardArea details.quiz-details")
        assert details.count() == 1 and not details.evaluate("el => el.open"), "Details should be collapsed by default"
        details.locator("summary").click()
        assert details.evaluate("el => el.open"), "Details should open on summary click"
        s.page.locator("#studyCardArea #gradeOk").click()

        # 2. Switch to Pattern mode inside Study tab (quiz-only persists)
        if s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        s.page.locator("#modeBar button[data-mode='pquiz']").click()
        s.page.locator("#studyCardArea #pqStartBtn").click()
        s.page.locator("#studyCardArea #pqRevealBtn").wait_for(state="visible")
        s.page.locator("#studyCardArea #pqRevealBtn").click()
        s.page.locator("#studyCardArea #pqAnsArea").wait_for(state="visible")
        s.page.locator("#studyCardArea #pqGOk").click()

        # 3. Switch to Loop tab (quiz-only persists)
        if s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        switch_tab(s.page, "loop")
        s.page.locator("#loopCardArea #loopStartBtn").click()
        s.page.locator("#loopCardArea #lfRevealBtn").wait_for(state="visible")
        assert s.page.locator("#loopCardArea .skeleton-wrap").count() == 0, "Skeleton wrap should not render in quiz-only Loop mode"
        s.page.locator("#loopCardArea #lfRevealBtn").click()
        s.page.locator("#loopCardArea #lfAnsArea").wait_for(state="visible")
        assert s.page.locator("#loopCardArea .pattern-box").count() == 0, "Pattern box should not render in quiz-only Loop mode"
        s.page.locator("#loopCardArea #lfGradeOk").click()

        # 4. Mobile viewport check on #tab-study
        if s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        switch_tab(s.page, "study")
        s.page.set_viewport_size({"width": 390, "height": 844})
        s.page.wait_for_timeout(100)
        overflow = s.page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, "Horizontal overflow detected on #tab-study in mobile viewport"
        s.assert_no_errors()


TESTS: list[tuple[str, Callable[[TestEnv], None]]] = [
    ("T1-01", test_T1_01_onboarding_empty_state_byo),
    ("T1-02", test_T1_02_byo_bundle_upload_boots_app),
    ("T1-03", test_T1_03_bundle_persists_across_reload),
    ("T1-04", test_T1_04_service_worker_registers_cleanly),
    ("T1-05", test_T1_05_spiral_round1_hides_answer_and_hooks_before_reveal),
    ("T1-06", test_T1_06_spiral_completes_all_4_rounds_to_summary),
    ("T1-07", test_T1_07_single_focus_en2ja_and_ja2en),
    ("T1-08", test_T1_08_single_focus_mcq_and_workshop),
    ("T1-09", test_T1_09_recall_timer_measures_positive_latency),
    ("T1-10", test_T1_10_timer_off_allows_fast_clear_and_skips_round2_without_fake_ms),
    ("T1-11", test_T1_11_custom_latency_threshold_modal_persists),
    ("T1-12", test_T1_12_recall_automaticity_slow_classification),
    ("T1-13", test_T1_13_revealed_card_shows_all_3_hook_axes),
    ("T1-14", test_T1_14_hooks_strictly_hidden_before_reveal_in_study),
    ("T1-15", test_T1_15_user_hook_edit_persists_across_reload),
    ("T1-16", test_T1_16_ai_hooks_override_base_bundle_hooks),
    ("T1-17", test_T1_17_verb_family_selector_has_all_13_canonical_families),
    ("T1-18", test_T1_18_transitive_trap_includes_empty_pt_verbs),
    ("T1-19", test_T1_19_imperial_4_categories_filter_imported_questions),
    ("T1-20", test_T1_20_loop_level_selector_contract),
    ("T1-21", test_T1_21_loop_target_selector_includes_ext_cloze),
    ("T1-22", test_T1_22_ext_cloze_national_delivers_only_national_questions),
    ("T1-23", test_T1_23_mcq_level_and_family_badges_render),
    ("T1-24", test_T1_24_vocab_confusable_and_stage5_not_misclassified_as_prep_pattern),
    ("T1-25", test_T1_25_common_and_march_level_filters),
    ("T1-26", test_T1_26_mcq_displays_why_and_trap_after_choice),
    ("T1-27", test_T1_27_six_canonical_error_tag_buttons_exist),
    ("T1-28", test_T1_28_selected_error_tags_persist_across_reload),
    ("T1-29", test_T1_29_weakness_diagnostics_and_err_reason_filter),
    ("T1-30", test_T1_30_legacy_error_tags_remain_readable),
    ("T1-31", test_T1_31_kioku_hakase_tab1_mistake_review_prompt),
    ("T1-32", test_T1_32_kioku_hakase_tab3_pretest_chat_prompt),
    ("T1-33", test_T1_33_kioku_hakase_tab5_teach_chat_prompt),
    ("T1-34", test_T1_34_json_pack_prompt_uses_canonical_schema_and_imperial_focus),
    ("T1-35", test_T1_35_ai_pack_file_upload_updates_badge_and_persists),
    ("T1-36", test_T1_36_ai_pack_paste_textarea_import),
    ("T1-37", test_T1_37_duplicate_reimport_deduplicates_without_inflating_counts),
    ("T1-38", test_T1_38_ai_pack_export_and_reset_preserves_srs),
    ("T1-39", test_T1_39_study_tab_reveal_grade_and_undo),
    ("T1-40", test_T1_40_pattern_srs_bidirectional_trainer),
    ("T1-41", test_T1_41_synonyms_tab_renders_synthetic_groups),
    ("T1-42", test_T1_42_schedule_tab_stage_and_batch_breakdown),
    ("T1-43", test_T1_43_explorer_search_modal_and_wiki_markdown),
    ("T1-44", test_T1_44_repo_byo_hygiene_and_gitignore),
    ("T1-45", test_T1_45_theme_toggle_persists_across_reload),
    ("T1-46", test_T1_46_quiz_only_focus_tab),
    ("T1-52", lambda env: test_T1_52_phase1_learning_efficiency_improvements(env)),
    ("T1-53", lambda env: test_T1_53_phase2_learning_efficiency_improvements(env)),
    ("T1-54", lambda env: test_T1_54_phase3_learning_efficiency_improvements(env)),
]


def test_T1_47_focus_overlay_and_tab_isolation(env: TestEnv) -> None:
    """Inactive tabs stay hidden (CSS specificity), and starting Study/Loop/PatternQuiz enters full-screen focus overlay."""
    with env.new_session(viewport={"width": 390, "height": 844}) as s:
        boot_with_synthetic(s.page, s.base_url)

        # 1. Verify inactive .tab-panel.stack elements are hidden (not leaking below active tab)
        switch_tab(s.page, "study")
        inactive_visible = s.page.evaluate(
            """() => Array.from(document.querySelectorAll('.tab-panel:not(.active)')).filter(el => getComputedStyle(el).display !== 'none').length"""
        )
        assert inactive_visible == 0, f"Expected 0 visible inactive tab panels, got {inactive_visible}"

        # 2. Study tab: start -> focus overlay active, topbar & modeBar hidden, focusTopbar visible
        s.page.locator("#startSessionBtn").click()
        s.page.wait_for_selector("body.focus-study-active")
        assert s.page.locator("#focusTopbar").is_visible()
        assert not s.page.locator("#mainNav").is_visible()
        assert not s.page.locator("#modeBar").is_visible()
        assert s.page.locator("#revealBtn").is_visible()
        overflow = s.page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        assert not overflow, "Horizontal overflow in mobile focus mode"

        # Exit focus mode -> controls return
        s.page.locator("#focusExitBtn").click()
        assert not s.page.evaluate("document.body.classList.contains('focus-study-active')")
        assert s.page.locator("#mainNav").is_visible()
        assert s.page.locator("#modeBar").is_visible()

        # 3. Loop tab: start -> focus overlay active -> exit
        switch_tab(s.page, "loop")
        s.page.locator("#loopStartBtn").click()
        s.page.wait_for_selector("body.focus-study-active")
        assert s.page.locator("#focusTopbar").is_visible()
        s.page.locator("#focusExitBtn").click()
        assert not s.page.evaluate("document.body.classList.contains('focus-study-active')")

        # 4. Pattern Quiz mode inside Study tab: start -> focus overlay active -> exit
        switch_tab(s.page, "study")
        s.page.locator("#modeBar button[data-mode='pquiz']").click()
        s.page.locator("#pqStartBtn").click()
        s.page.wait_for_selector("body.focus-study-active")
        assert s.page.locator("#focusTopbar").is_visible()
        s.page.locator("#focusExitBtn").click()
        assert not s.page.evaluate("document.body.classList.contains('focus-study-active')")

        s.assert_no_errors()





def _unused():
    pass


def test_T1_47_gemini_auto_assist_mocked_flow(env: TestEnv) -> None:
    """Gemini auto-assist sends minimal payload via GAS, saves reviews to IDB, renders hidden-answer mini-quiz, and handles errors safely."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # 1. Without GAS configured, clicking #gemRunBtn shows safe guidance error without crashing
        switch_tab(s.page, "loop")
        open_ai_panel(s.page)
        s.page.locator("#gemRunBtn").click()
        s.page.locator("#gemErrorBox").wait_for(state="visible")
        assert "GAS連携が未設定" in s.page.locator("#gemErrorBox").inner_text()

        # 2. Configure mock GAS endpoint and intercept requests
        captured_payloads = []
        mock_gas_url = "https://script.google.com/macros/s/MOCK_DEPLOY_ID/exec"

        def handle_gas(route):
            req = route.request
            if req.method == "GET" and "action=ping" in req.url:
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body='{"ok":true,"version":"1.2.0","geminiConfigured":true,"geminiModel":"gemini-2.5-flash"}',
                )
                return
            if req.method == "POST":
                import json
                body = json.loads(req.post_data or "{}")
                captured_payloads.append(body)
                if body.get("action") == "gemini_assist":
                    words = (body.get("payload") or {}).get("words") or []
                    first = words[0]
                    resp = {
                        "ok": True,
                        "model": "gemini-2.5-flash",
                        "generatedAt": "2026-11-30T20:00:00.000Z",
                        "batchId": "gem-test-1",
                        "pack": {
                            "version": "1.0",
                            "generatedAt": "2026-11-30T20:00:00.000Z",
                            "model": "gemini-2.5-flash",
                            "summary": "他動詞と前置詞の使い分けに注意。",
                            "items": [
                                {
                                    "wid": first["wid"],
                                    "word": first["word"],
                                    "meaning": first.get("meaning", ""),
                                    "memo": "直後に目的語を置く他動詞。",
                                    "confusion_point": "about を入れないよう注意。",
                                    "check_phrase": f"{first['word']} the plan",
                                    "hook": {"kn": "テストフック", "et": "", "mn": "直結イメージ", "co": "直接"},
                                    "mini_quiz": {
                                        "family": "transitive_trap",
                                        "level": "national",
                                        "stem": "We should (    ) the plan carefully.",
                                        "ja": "私たちは計画を慎重に議論すべきだ。",
                                        "choices": [first["word"], f"{first['word']} about", "talk", "speak"],
                                        "answer": 0,
                                        "why": "他動詞のため前置詞は不要。",
                                        "trap": "⚠️ 前置詞を付けない",
                                    },
                                }
                            ],
                        },
                    }
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(resp))
                    return
            route.fulfill(status=200, content_type="application/json", body='{"ok":true}')

        s.page.route("https://script.google.com/**", handle_gas)

        # Configure GAS in Wiki tab and verify Gemini ping
        switch_tab(s.page, "wiki")
        s.page.locator("#syncUrlInput").fill(mock_gas_url)
        s.page.locator("#syncKeyInput").fill("test-secret")
        s.page.locator("#syncSavePullBtn").click()
        s.page.locator("#syncGeminiCheckBtn").click()
        s.page.wait_for_function(
            "() => (document.getElementById('syncGeminiStatus')?.textContent || '').includes('gemini-2.5-flash')"
        )

        # 3. Trigger Gemini auto-assist in Loop tab
        switch_tab(s.page, "loop")
        open_ai_panel(s.page)
        s.page.locator("#gemCountSel").select_option("3")
        s.page.locator("#gemRunBtn").click()

        # Verify minimal payload sent (only 3 words, not full bundle)
        s.page.wait_for_function("() => !!document.querySelector('.gem-quiz-box')")
        gem_posts = [p for p in captured_payloads if p.get("action") == "gemini_assist"]
        assert len(gem_posts) == 1
        assert len(gem_posts[0]["payload"]["words"]) <= 3

        # Answer is hidden until user clicks a choice
        ans_box = s.page.locator("#gemAns-0")
        assert not ans_box.is_visible()
        s.page.locator(".gem-choice-btn[data-qidx='0'][data-cidx='0']").click()
        assert ans_box.is_visible()
        assert "正解" in ans_box.inner_text()

        # 4. Reload page and verify IDB persistence of aiReviews
        s.page.reload()
        s.page.locator("#tab-study").wait_for(state="visible")
        switch_tab(s.page, "loop")
        open_ai_panel(s.page)
        assert s.page.locator(".gem-quiz-box").count() >= 1
        s.assert_no_errors()


def test_T1_48_drive_mediated_gemini_pro_flow(env: TestEnv) -> None:
    """Drive-mediated Gemini Pro flow pushes weakWordsMd, pulls systan_ai_inbox.json, and saves to IDB + Drive."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        captured_posts = []
        mock_gas_url = "https://script.google.com/macros/s/MOCK_DRIVE_ID/exec"

        def handle_gas(route):
            import json
            req = route.request
            if req.method == "GET" and "action=pull_ai_inbox" in req.url:
                inbox_payload = {
                    "summary": "Drive経由の弱点整理",
                    "items": [
                        {
                            "wid": "s1-1",
                            "word": "achieve",
                            "memo": "他動詞で目的語を直後に取る。",
                            "confusion_point": "reach / accomplish との文脈差に注意。",
                            "check_phrase": "achieve the goal (目標を達成する)",
                            "mini_quiz": {
                                "family": "transitive_trap",
                                "level": "national",
                                "stem": "She worked hard to (    ) her goal.",
                                "ja": "彼女は目標を達成するために一生懸命働いた。",
                                "choices": ["achieve", "achieve to", "arrive", "succeed"],
                                "answer": 0,
                                "why": "achieve は他動詞で前置詞不要。",
                                "trap": "⚠️ achieve to にしない",
                            },
                        }
                    ],
                }
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "ok": True,
                        "found": True,
                        "fileName": "systan_ai_inbox.json",
                        "rawText": "```json\n" + json.dumps(inbox_payload) + "\n```",
                    }),
                )
                return
            if req.method == "POST":
                body = json.loads(req.post_data or "{}")
                captured_posts.append(body)
                route.fulfill(status=200, content_type="application/json", body='{"ok":true,"batchId":"gem-drive-1"}')
                return
            route.fulfill(status=200, content_type="application/json", body='{"ok":true}')

        s.page.route("https://script.google.com/**", handle_gas)

        switch_tab(s.page, "wiki")
        s.page.locator("#syncUrlInput").fill(mock_gas_url)
        s.page.locator("#syncKeyInput").fill("drive-secret")
        s.page.locator("#syncSavePullBtn").click()

        switch_tab(s.page, "loop")
        open_ai_panel(s.page)
        s.page.locator("#gemPushWeakDriveBtn").click()
        s.page.wait_for_timeout(300)
        assert any(p.get("weakWordsMd") for p in captured_posts), "weakWordsMd should be sent to GAS"

        s.page.locator("#gemPullInboxBtn").click()
        s.page.wait_for_function("() => !!document.querySelector('.gem-quiz-box')")
        assert any(p.get("action") == "save_ai_review" for p in captured_posts), "save_ai_review should sync back to Drive"
        s.assert_no_errors()


def test_T1_49_auto_save_remote_ai_reviews_on_sync(env: TestEnv) -> None:
    """Background sync (?action=state&includeReviews=1) automatically saves new Drive AI reviews to IDB & extPack without manual import."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        mock_gas_url = "https://script.google.com/macros/s/MOCK_AUTO_ID/exec"

        def handle_gas(route):
            import json
            req = route.request
            if req.method == "GET" and "action=state" in req.url:
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "ok": True,
                        "state": None,
                        "reviews": {
                            "version": 1,
                            "batches": [
                                {
                                    "id": "gem-auto-batch-1",
                                    "generatedAt": "2026-11-30T22:00:00.000Z",
                                    "model": "gemini-pro-drive-auto",
                                    "targetLabel": "Drive自動保存 (Gemini出力Doc)",
                                    "summary": "自動同期された弱点メモ",
                                    "items": [
                                        {
                                            "wid": "s1-1",
                                            "word": "achieve",
                                            "memo": "自動保存された復習メモ。",
                                            "confusion_point": "reach との区別。",
                                            "check_phrase": "achieve success",
                                            "mini_quiz": {
                                                "family": "transitive_trap",
                                                "level": "national",
                                                "stem": "He managed to (    ) great success.",
                                                "ja": "彼は大きな成功を収めた。",
                                                "choices": ["achieve", "achieve to", "arrive", "succeed"],
                                                "answer": 0,
                                                "why": "他動詞。",
                                                "trap": "⚠️ 前置詞不要",
                                            },
                                        }
                                    ],
                                }
                            ],
                        },
                    }),
                )
                return
            route.fulfill(status=200, content_type="application/json", body='{"ok":true}')

        s.page.route("https://script.google.com/**", handle_gas)

        # Configure GAS sync once, then reload so bootApp -> pullStateInBackground runs automatically
        switch_tab(s.page, "wiki")
        s.page.locator("#syncUrlInput").fill(mock_gas_url)
        s.page.locator("#syncKeyInput").fill("auto-secret")
        s.page.locator("#syncSavePullBtn").click()
        s.page.wait_for_timeout(300)

        s.page.reload()
        s.page.locator("#tab-study").wait_for(state="visible")
        s.page.wait_for_timeout(500)

        # Verify AI review was automatically saved to IDB and rendered without clicking import
        switch_tab(s.page, "loop")
        open_ai_panel(s.page)
        assert s.page.locator(".gem-quiz-box").count() >= 1
        s.assert_no_errors()


def test_T1_50_stasap_verb_pattern_front_and_notation(env: TestEnv) -> None:
    """Verb cards show Stasap-style patterns on the front (e.g. mention O, provide A with B, prevent O from ~ing, enable O to do), while non-verbs show headword only."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # 1. Verify Stasap notation in Synonyms tab
        switch_tab(s.page, "synonyms")
        syn_txt = s.page.locator("#synGroupList").inner_text()
        assert "discuss O" in syn_txt, f"Expected 'discuss O' in synonyms tab"
        assert "mention O to 人" in syn_txt, f"Expected 'mention O to 人' in synonyms tab"
        assert "provide A with B" in syn_txt, f"Expected 'provide A with B' in synonyms tab"

        # 2. Verify Study card front renders Stasap pattern in synonym group drill on mobile viewport
        s.page.set_viewport_size({"width": 390, "height": 844})
        s.page.locator(".syn-drill-btn").first.click()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyCardArea #revealBtn").wait_for(state="visible")
        hw_txt = s.page.locator("#studyCardArea .headword").inner_text().strip()
        assert hw_txt in ("discuss O", "explain O to 人", "mention O", "inform A of B"), f"Unexpected headword: {hw_txt}"
        overflow = s.page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, "Horizontal overflow detected on mobile Study card with pattern headword"

        # 3. Verify patterns mode shows Stasap notation (~ing / to do) on card front
        if s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        s.page.locator("#modeBar button[data-mode='patterns']").click()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyCardArea #revealBtn").wait_for(state="visible")
        pat_hw = s.page.locator("#studyCardArea .headword").inner_text().strip()
        assert " " in pat_hw, f"Expected verb pattern on front in patterns mode, got: {pat_hw}"
        s.assert_no_errors()


def test_T1_51_adaptive_applied_questions_progression(env: TestEnv) -> None:
    """Adaptive applied questions progress from basic en2jp -> pat_cloze -> mcq -> guided_ja2en -> free_recall for pattern-bearing words, with toggle."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # Seed 5 pattern-bearing due words across all 5 familiarity tiers in localStorage and reload
        s.page.evaluate("""() => {
            const raw = localStorage.getItem('systan_srs_state_v2');
            const st = JSON.parse(raw);
            const d = new Date();
            d.setHours(0, 0, 0, 0);
            const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
            for (const k of Object.keys(st.cards)) {
                st.cards[k].due = '2099-12-31';
                st.cards[k].dueTs = 0;
            }
            const [k1, k2, k3, k4, k5] = ['SYN-S1-01', 'SYN-S1-05', 'SYN-S1-07', 'SYN-S1-10', 'SYN-S1-11'];
            st.cards[k1] = { st:'review', step:1, iv:1, fsrsS:1.2, fsrsD:5, reps:1, lapses:0, lastGrade:'ok', due:today, dueTs:0, note:'' };
            st.cards[k2] = { st:'review', step:2, iv:4, fsrsS:4.5, fsrsD:5, reps:2, lapses:0, lastGrade:'ok', due:today, dueTs:0, note:'' };
            st.cards[k3] = { st:'review', step:3, iv:8, fsrsS:8.5, fsrsD:5, reps:3, lapses:0, lastGrade:'ok', due:today, dueTs:0, note:'' };
            st.cards[k4] = { st:'review', step:3, iv:16, fsrsS:16.0, fsrsD:5, reps:4, lapses:0, lastGrade:'ok', due:today, dueTs:0, note:'' };
            st.cards[k5] = { st:'review', step:3, iv:24, fsrsS:24.0, fsrsD:5, reps:5, lapses:0, lastGrade:'ok', due:today, dueTs:0, note:'' };
            st.adaptiveApplied = true;
            localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
        }""")
        s.page.reload()
        s.page.locator("#tab-study.active").wait_for(state="visible")

        # 1. Standby screen shows adaptive breakdown across all 5 tiers and toggle ON
        chk = s.page.locator("#adaptiveAppliedChk")
        assert chk.is_visible() and chk.is_checked(), "Adaptive applied checkbox should be visible and checked"
        bd = s.page.locator('[data-testid="adaptive-breakdown"]')
        assert bd.is_visible(), "Adaptive breakdown should be visible on standby"
        bd_txt = bd.inner_text()
        for expected in ("基本", "型穴埋め", "実戦4択", "ガイド日→英", "白紙記述"):
            assert expected in bd_txt, f"Expected '{expected}' in breakdown: {bd_txt}"

        # 2. Toggle OFF -> all cards become basic (no adaptive breakdown applied badges other than 基本)
        chk.uncheck()
        bd_off_txt = s.page.locator('[data-testid="adaptive-breakdown"]').inner_text()
        for hidden_lbl in ("型穴埋め", "実戦4択", "ガイド日→英", "白紙記述"):
            assert hidden_lbl not in bd_off_txt, f"Expected only basic when toggled OFF, got: {bd_off_txt}"

        # 3. Toggle back ON and start session
        s.page.locator("#adaptiveAppliedChk").check()
        s.page.locator("#startSessionBtn").click()

        # Walk through all 5 cards and verify each mode works cleanly
        seen_modes = []
        for _ in range(5):
            tier_badge = s.page.locator('[data-testid="adaptive-tier-badge"]')
            if tier_badge.count() > 0:
                seen_modes.append(tier_badge.first.inner_text().strip())
            else:
                seen_modes.append("basic")

            if s.page.locator("#studyMcqChoicesGrid").count() > 0:
                # MCQ card: click first choice, verify feedback, then grade Good
                s.page.locator("#studyMcqChoicesGrid .mcq-btn").first.click()
                s.page.locator("#studyMcqFeedback").wait_for(state="visible")
                s.page.locator("#gradeOk").click()
            else:
                # Flashcard (basic, pat_cloze, guided_ja2en, or free_recall)
                s.page.locator("#revealBtn").click()
                s.page.locator("#answerArea").wait_for(state="visible")
                s.page.locator("#gradeOk").click()

        assert "basic" in seen_modes, f"Expected basic mode in {seen_modes}"
        assert any("型穴埋め" in m for m in seen_modes), f"Expected pat_cloze mode in {seen_modes}"
        assert any("実戦4択" in m for m in seen_modes), f"Expected mcq mode in {seen_modes}"
        assert any("ガイド日→英" in m for m in seen_modes), f"Expected guided_ja2en mode in {seen_modes}"
        assert any("白紙記述" in m for m in seen_modes), f"Expected free_recall mode in {seen_modes}"
        s.assert_no_errors()


def test_T1_52_phase1_learning_efficiency_improvements(env: TestEnv) -> None:
    """Phase 1 (#1, #2, #3, #6, #9): auto-hint OFF, targetTimeSec, same-day FSRS + repeat guard, exam distribution, and fuzz."""
    def _local_today_offsets(page, offsets: list[int]) -> dict[int, str]:
        raw = page.evaluate(
            """(offs) => {
                const res = {};
                for (const off of offs) {
                    const d = new Date();
                    d.setHours(0, 0, 0, 0);
                    d.setDate(d.getDate() + off);
                    res[off] = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                }
                return res;
            }""",
            offsets,
        )
        return {int(k): v for k, v in raw.items()}

    # 1. #2 Default auto-hint OFF & #3 Format-specific targetTimeSec (en2jp: 2.5s)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        note = s.page.locator("[data-testid='manual-hint-note']").first
        note.wait_for(state="visible")
        assert s.page.locator("#studyAutoHintIntervalSel").count() == 0, "Auto-hint dropdown should be removed"

        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        s.page.locator("#latencyReadout").wait_for(state="visible")
        # Wait until latency readout crosses ~2.5s (en2jp targetTimeSec=2.5 -> Good recommended, not Easy)
        s.page.wait_for_function(
            "() => parseFloat((document.getElementById('latencyReadout')?.textContent || '0')) >= 2.45",
            timeout=6000,
        )
        s.page.locator("#revealBtn").click()
        readout_txt = s.page.locator("#latencyReadout").inner_text().strip()
        m = re.search(r"([\d.]+)", readout_txt)
        assert m, f"Expected numeric latency readout, got {readout_txt!r}"
        sec = float(m.group(1))
        assert 2.2 <= sec < 3.6, f"Expected readout in [2.2s, 3.6s), got {sec}s"
        assert s.page.locator("#studyHintsHost .step-hint-item").count() == 0, (
            "Auto-hint OFF must not auto-reveal any hint while waiting"
        )
        ok_cls = (s.page.locator("#gradeOk").get_attribute("class") or "").split()
        easy_cls = (s.page.locator("#gradeEasy").get_attribute("class") or "").split()
        assert "recommended" in ok_cls, f"Expected #gradeOk to be recommended at {sec}s on en2jp, got class={ok_cls}"
        assert "recommended" not in easy_cls, f"Expected #gradeEasy NOT recommended at {sec}s on en2jp, got class={easy_cls}"
        s.assert_no_errors()

    # 2. #1 Same-day short-term stability & Loop spiral duplicate-rep guard
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        dates = _local_today_offsets(s.page, [0])
        today = dates[0]
        target_wid = "SYN-S1-01"

        s.page.evaluate(
            """([wid, today]) => {
                const raw = localStorage.getItem('systan_srs_state_v2');
                const st = JSON.parse(raw);
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.cards[wid] = {
                    st: 'review',
                    step: 2,
                    iv: 2,
                    ef: 2.3,
                    fsrsS: 2.0,
                    fsrsD: 5.0,
                    reps: 2,
                    lapses: 0,
                    streakFast: 0,
                    lastGrade: 'ok',
                    lastReviewTs: Date.now() - 3600000,
                    due: today,
                    dueTs: 0,
                    note: ''
                };
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [target_wid, today],
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()

        st_after_study = read_local_state(s.page)
        updated = st_after_study["cards"][target_wid]
        assert updated["fsrsS"] > 2.2, f"Expected same-day FSRS-5 short-term stability fsrsS > 2.2, got {updated['fsrsS']}"
        assert updated["fsrsD"] == 5.0, f"Expected same-day difficulty fsrsD === 5.0, got {updated['fsrsD']}"
        assert updated["reps"] == 3, f"Expected reps 2->3 in Study, got {updated['reps']}"

        # Spiral duplicate-rep guard in #tab-loop (Stage 1 #1-#2)
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "spiral")
        select_loop_target(s.page, "stage_batch")
        s.page.locator("#loopStageSel").select_option("1")
        s.page.locator("#loopRangeFrom").fill("1")
        s.page.locator("#loopRangeTo").fill("2")
        s.page.locator("#loopApplyRangeBtn").click()

        st_pre_loop = read_local_state(s.page)
        reps_before_1 = st_pre_loop["cards"]["SYN-S1-01"].get("reps", 0)
        reps_before_2 = st_pre_loop["cards"]["SYN-S1-02"].get("reps", 0)

        start_loop_session(s.page)
        # Round 1: grade Tri so both words enter weakIds and appear in Round 3 ja2en
        r1_cnt = _complete_flash_round(s.page, "#lfGradeTri", max_cards=10)
        assert r1_cnt == 2, f"Expected 2 cards in narrow Round 1 spiral, got {r1_cnt}"
        st_after_r1 = read_local_state(s.page)
        assert st_after_r1["cards"]["SYN-S1-01"]["reps"] == reps_before_1 + 1
        assert st_after_r1["cards"]["SYN-S1-02"]["reps"] == reps_before_2 + 1

        # Round 2: skip Workshop
        s.page.locator("#hwSkipRoundBtn").wait_for(state="visible")
        s.page.locator("#hwSkipRoundBtn").click()

        # Round 3: ja2en -> sameSessionRepeat must prevent duplicate reps increment
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        r3_cnt = _complete_flash_round(s.page, "#lfGradeOk", max_cards=10)
        assert r3_cnt >= 2, f"Expected >=2 cards in Round 3 ja2en, got {r3_cnt}"
        st_after_r3 = read_local_state(s.page)
        assert st_after_r3["cards"]["SYN-S1-01"]["reps"] == reps_before_1 + 1, (
            f"Duplicate rep increment in Round 3 for SYN-S1-01: {reps_before_1+1} -> {st_after_r3['cards']['SYN-S1-01']['reps']}"
        )
        assert st_after_r3["cards"]["SYN-S1-02"]["reps"] == reps_before_2 + 1, (
            f"Duplicate rep increment in Round 3 for SYN-S1-02: {reps_before_2+1} -> {st_after_r3['cards']['SYN-S1-02']['reps']}"
        )

        # Round 4: MCQ -> still no duplicate reps increment
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        r4_cnt = _complete_mcq_round(s.page, choice_idx=0, max_cards=10)
        assert r4_cnt >= 2
        st_after_r4 = read_local_state(s.page)
        assert st_after_r4["cards"]["SYN-S1-01"]["reps"] == reps_before_1 + 1
        assert st_after_r4["cards"]["SYN-S1-02"]["reps"] == reps_before_2 + 1
        s.assert_no_errors()

    # 3. #6 Exam-date distribution (+20d window [15..18] and exam-day daysToExam<=0 guard) + #9 Fuzz factor
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        dates = _local_today_offsets(s.page, [0, 15, 16, 17, 18, 20])
        today = dates[0]
        exam_20 = dates[20]
        allowed_window = {dates[15], dates[16], dates[17], dates[18]}

        exam_inp = s.page.locator("#fsrsExamDateInput")
        exam_inp.wait_for(state="visible")
        exam_inp.fill(exam_20)
        exam_inp.dispatch_event("change")
        assert read_local_state(s.page).get("fsrsSettings", {}).get("examDate") == exam_20

        seeded_8 = s.page.evaluate(
            """(today) => {
                const raw = localStorage.getItem('systan_srs_state_v2');
                const st = JSON.parse(raw);
                const keys = Object.keys(st.cards);
                for (const k of keys) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                const picked = keys.slice(0, 8);
                const ts = Date.now() - 30 * 86400000;
                for (const k of picked) {
                    st.cards[k] = {
                        st: 'review',
                        step: 3,
                        iv: 30,
                        ef: 2.4,
                        fsrsS: 30,
                        fsrsD: 5.0,
                        reps: 4,
                        lapses: 0,
                        streakFast: 0,
                        lastGrade: 'ok',
                        lastReviewTs: ts,
                        masteredFreeRecall: false,
                        due: today,
                        dueTs: 0,
                        note: ''
                    };
                }
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
                return picked;
            }""",
            today,
        )
        assert len(seeded_8) == 8
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")

        chk = s.page.locator("#adaptiveAppliedChk")
        if chk.is_checked():
            chk.uncheck()
        s.page.locator("#startSessionBtn").click()
        for _ in range(8):
            s.page.locator("#revealBtn").click()
            s.page.locator("#gradeOk").click()
            s.page.wait_for_timeout(20)

        st_exam = read_local_state(s.page)
        dues = [st_exam["cards"][k]["due"] for k in seeded_8]
        assert exam_20 not in dues, f"Expected 0 cards due on exam day {exam_20}, got {dues}"
        assert all(d in allowed_window for d in dues), (
            f"Expected all 8 cards in 2-5d pre-exam window {sorted(allowed_window)}, got {dues}"
        )
        assert len(set(dues)) >= 2, f"Expected load balancing across >=2 dates, got {dues}"

        # Verify daysToExam === 0 (exam today) never yields iv === 0 on passing grades
        exam_inp = s.page.locator("#fsrsExamDateInput")
        exam_inp.fill(today)
        exam_inp.dispatch_event("change")
        s.page.evaluate(
            """([wid, today]) => {
                const raw = localStorage.getItem('systan_srs_state_v2');
                const st = JSON.parse(raw);
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.cards[wid] = {
                    st: 'review', step: 3, iv: 10, ef: 2.4, fsrsS: 10, fsrsD: 5.0,
                    reps: 4, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 10 * 86400000, masteredFreeRecall: false,
                    due: today, dueTs: 0, note: ''
                };
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [seeded_8[0], today],
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        iv_exam_day = read_local_state(s.page)["cards"][seeded_8[0]]["iv"]
        assert iv_exam_day >= 1, f"Expected iv >= 1 when daysToExam <= 0, got {iv_exam_day}"

        # 4. #9 Fuzz factor: clear #fsrsExamDateInput, seed 12 identical mature cards, verify ±6% spread & >=2 values
        exam_inp = s.page.locator("#fsrsExamDateInput")
        exam_inp.wait_for(state="visible")
        exam_inp.fill("")
        exam_inp.dispatch_event("change")
        assert not read_local_state(s.page).get("fsrsSettings", {}).get("examDate"), (
            "Expected examDate to be cleared"
        )

        seeded_12 = s.page.evaluate(
            """(today) => {
                const raw = localStorage.getItem('systan_srs_state_v2');
                const st = JSON.parse(raw);
                const keys = Object.keys(st.cards);
                for (const k of keys) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                const picked = keys.slice(0, 12);
                const ts = Date.now() - 25 * 86400000;
                for (const k of picked) {
                    st.cards[k] = {
                        st: 'review',
                        step: 3,
                        iv: 25,
                        ef: 2.4,
                        fsrsS: 25,
                        fsrsD: 5.0,
                        reps: 4,
                        lapses: 0,
                        streakFast: 0,
                        lastGrade: 'ok',
                        lastReviewTs: ts,
                        masteredFreeRecall: false,
                        due: today,
                        dueTs: 0,
                        note: ''
                    };
                }
                st.adaptiveApplied = false;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
                return picked;
            }""",
            today,
        )
        assert len(seeded_12) == 12
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        assert s.page.locator("#fsrsExamDateInput").input_value() == ""
        s.page.locator("#startSessionBtn").click()
        base_iv = None
        for idx in range(12):
            s.page.locator("#revealBtn").click()
            if idx == 0:
                m_base = re.search(r"(\d+)\s*日後", s.page.locator("#gradeOk .grade-next").inner_text())
                assert m_base, f"Expected base interval in #gradeOk .grade-next, got {s.page.locator('#gradeOk .grade-next').inner_text()!r}"
                base_iv = int(m_base.group(1))
            s.page.locator("#gradeOk").click()
            s.page.wait_for_timeout(20)

        st_fuzz = read_local_state(s.page)
        ivs = [st_fuzz["cards"][k]["iv"] for k in seeded_12]
        assert base_iv is not None
        expected_delta = max(1, round(base_iv * 0.05))
        assert all(abs(iv - base_iv) <= (expected_delta + 1) for iv in ivs), (
            f"Fuzz intervals drifted beyond ±5% (+1d) of base {base_iv} (delta={expected_delta}): {ivs}"
        )
        assert len(set(ivs)) >= 2, f"Expected >=2 distinct fuzzed intervals across 12 identical cards, got {ivs}"
        s.assert_no_errors()


def test_T1_53_phase2_learning_efficiency_improvements(env: TestEnv) -> None:
    """Phase 2 (#4, #5, #7, #8): overt typing + early transition + en2jp alpha, >80 backlog Descending R, hidden MCQ ja + Loop retry, and Study interleaving + post-acq synonyms + unified Leech auto-suspend/release."""

    def _local_today_offsets(page, offsets: list[int]) -> dict[int, str]:
        raw = page.evaluate(
            """(offs) => {
                const res = {};
                for (const off of offs) {
                    const d = new Date();
                    d.setHours(0, 0, 0, 0);
                    d.setDate(d.getDate() + off);
                    res[off] = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                }
                return res;
            }""",
            offsets,
        )
        return {int(k): v for k, v in raw.items()}

    def _sum_daily_done(page) -> int:
        d = read_local_state(page).get("daily") or {}
        if "done" in d:
            return int(d["done"])
        return sum(int((v or {}).get("done", 0)) for v in d.values() if isinstance(v, dict))

    # 1. #4 Overt typing + early transition (reps>=2, s>=2) + en2jp recognition alpha (0.65 < 1.2)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        today = _local_today_offsets(s.page, [0])[0]

        def _seed_discuss(reps: int, fsrs_s: float, adaptive: bool) -> None:
            s.page.evaluate(
                """([today, reps, fsrsS, adaptive]) => {
                    const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                    for (const k of Object.keys(st.cards)) {
                        st.cards[k].due = '2099-12-31';
                        st.cards[k].dueTs = 0;
                    }
                    st.cards['SYN-S1-01'] = {
                        st: 'review',
                        step: 1,
                        iv: 2,
                        ef: 2.3,
                        fsrsS: fsrsS,
                        fsrsD: 5.0,
                        reps: reps,
                        lapses: 0,
                        streakFast: 0,
                        lastGrade: 'ok',
                        lastReviewTs: Date.now() - 2 * 86400000,
                        masteredFreeRecall: false,
                        due: today,
                        dueTs: 0,
                        note: ''
                    };
                    st.adaptiveApplied = adaptive;
                    localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
                }""",
                [today, reps, fsrs_s, adaptive],
            )
            s.page.reload(wait_until="domcontentloaded")
            s.page.locator("#tab-study.active").wait_for(state="visible")

        # 1a. Identical fsrsS: 2.0 due card graded Good in en2jp (0.65) vs free_recall (1.2)
        _seed_discuss(reps=1, fsrs_s=2.0, adaptive=False)
        chk_timer = s.page.locator("#timerToggleChk")
        if chk_timer.is_checked():
            chk_timer.uncheck()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        s_en2jp = read_local_state(s.page)["cards"]["SYN-S1-01"]["fsrsS"]

        _seed_discuss(reps=1, fsrs_s=2.0, adaptive=False)
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        chk_timer = s.page.locator("#timerToggleChk")
        if chk_timer.is_checked():
            chk_timer.uncheck()
        s.page.locator("#startSessionBtn").click()
        assert "議論" in s.page.locator("#studyCardArea").inner_text()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        s_free = read_local_state(s.page)["cards"]["SYN-S1-01"]["fsrsS"]
        assert 2.0 < s_en2jp < s_free, (
            f"Expected en2jp recognition alpha (0.65) to grow fsrsS strictly less than free_recall (1.2): en2jp={s_en2jp}, free={s_free}"
        )

        # 1b. Early transition: reps=2, fsrsS=2.2 graduates from en2jp to Lv.1 (pat_cloze/cloze/free_recall, not mcq)
        _seed_discuss(reps=2, fsrs_s=2.2, adaptive=True)
        bd_txt = s.page.locator("[data-testid='adaptive-breakdown']").inner_text()
        assert "型穴埋め" in bd_txt and "基本" not in bd_txt and "実戦4択" not in bd_txt, f"Unexpected Lv.1 breakdown: {bd_txt}"
        s.page.locator("#startSessionBtn").click()
        tier_txt = s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()
        assert "応用Lv.1" in tier_txt and "型穴埋め" in tier_txt, (
            f"Expected reps=2, fsrsS=2.2 to graduate to Lv.1 pat_cloze, got {tier_txt!r}"
        )
        assert s.page.locator("[data-testid='typed-recall-input']").is_visible()
        s.page.locator("#focusExitBtn").click()

        # Custom word with no pattern and no phrase at reps=2, fsrsS=2.2 stays on receptive Lv.1 mcq (NOT forced into free_recall)
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [{
                    id: 'CUSTOM-LV1', s: 1, n: 9501, w: 'luminescent',
                    ipa: '', pos: '形容詞', ph: '', m: '冷光を発する', rel: '', mk: '', dt: [], b: 'B9501-9550'
                }];
                st.cards['CUSTOM-LV1'] = {
                    st: 'review', step: 2, iv: 2, ef: 2.3, fsrsS: 2.2, fsrsD: 5.0,
                    reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 2 * 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        bd_fb = s.page.locator("[data-testid='adaptive-breakdown']").inner_text()
        assert "実戦4択" in bd_fb and "白紙記述" not in bd_fb and "ガイド日→英" not in bd_fb, (
            f"Expected receptive mcq fallback for non-pattern word, got {bd_fb!r}"
        )
        s.page.locator("#startSessionBtn").click()
        tier_fb = s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()
        assert "応用Lv.1" in tier_fb and "実戦4択" in tier_fb, f"Expected Lv.1 mcq badge, got {tier_fb!r}"
        s.page.locator("#focusExitBtn").click()

        # 1c. Overt typing in Study free_recall: exact / word_only / mismatch / empty reveal
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        s.page.locator("#startSessionBtn").click()
        inp = s.page.locator("[data-testid='typed-recall-input']")
        inp.wait_for(state="visible")
        assert s.page.evaluate("() => document.activeElement?.id") != "studyRecallInput", (
            "Typed recall input must NOT autofocus on card render"
        )
        # Verb with pattern ('discuss') -> typing bare word gives 'word_only'
        inp.fill("discuss")
        inp.press("Enter")
        fb = s.page.locator("[data-testid='typed-recall-feedback']")
        fb.wait_for(state="visible")
        assert fb.get_attribute("data-status") == "word_only", (
            f"Expected word_only for 'discuss' on verb-with-pattern, got {fb.get_attribute('data-status')}"
        )
        assert "recommended" in (s.page.locator("#gradeTri").get_attribute("class") or "").split()
        s.page.locator("#focusExitBtn").click()

        # Exact pattern typing -> 'exact'
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        s.page.locator("#startSessionBtn").click()
        inp = s.page.locator("[data-testid='typed-recall-input']")
        inp.fill("discuss O")
        inp.press("Enter")
        fb = s.page.locator("[data-testid='typed-recall-feedback']")
        fb.wait_for(state="visible")
        assert fb.get_attribute("data-status") == "exact", (
            f"Expected exact for 'discuss O', got {fb.get_attribute('data-status')}"
        )
        assert "recommended" not in (s.page.locator("#gradeX").get_attribute("class") or "").split()
        s.page.locator("#focusExitBtn").click()

        # Mismatch typing -> 'mismatch' & #gradeX recommended
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        s.page.locator("#startSessionBtn").click()
        inp = s.page.locator("[data-testid='typed-recall-input']")
        inp.fill("wronganswer")
        inp.press("Enter")
        fb = s.page.locator("[data-testid='typed-recall-feedback']")
        fb.wait_for(state="visible")
        assert fb.get_attribute("data-status") == "mismatch"
        assert "recommended" in (s.page.locator("#gradeX").get_attribute("class") or "").split()
        s.page.locator("#focusExitBtn").click()

        # Empty input + click #revealBtn -> normal covert reveal cleanly
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#answerArea").wait_for(state="visible")
        assert s.page.locator("[data-testid='typed-recall-feedback']").count() == 0
        s.page.locator("#focusExitBtn").click()

        # 1d. Overt typing in Loop ja2en
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "ja2en")
        select_loop_target(s.page, "stage_batch")
        s.page.locator("#loopStageSel").select_option("1")
        s.page.locator("#loopRangeFrom").fill("1")
        s.page.locator("#loopRangeTo").fill("1")
        s.page.locator("#loopApplyRangeBtn").click()
        start_loop_session(s.page)
        lf_inp = s.page.locator("[data-testid='typed-recall-input']")
        lf_inp.wait_for(state="visible")
        lf_inp.fill("discuss O")
        lf_inp.press("Enter")
        lf_fb = s.page.locator("[data-testid='typed-recall-feedback']")
        lf_fb.wait_for(state="visible")
        assert lf_fb.get_attribute("data-status") == "exact"

        s.page.locator("#lfPauseBtn").click()
        start_loop_session(s.page)
        s.page.locator("[data-testid='typed-recall-input']").fill("totallywrong")
        s.page.locator("[data-testid='typed-recall-input']").press("Enter")
        lf_fb2 = s.page.locator("[data-testid='typed-recall-feedback']")
        lf_fb2.wait_for(state="visible")
        assert lf_fb2.get_attribute("data-status") == "mismatch"
        assert "recommended" in (s.page.locator("#lfGradeX").get_attribute("class") or "").split()

        s.page.locator("#lfPauseBtn").click()
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfAnsArea").wait_for(state="visible")
        assert s.page.locator("[data-testid='typed-recall-feedback']").count() == 0
        s.assert_no_errors()

    # 2. #5 Backlog Descending Retrievability (> 80 due)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        dates = _local_today_offsets(s.page, [0, -30])
        today, past30 = dates[0], dates[-30]

        s.page.evaluate(
            """([today, past30]) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [];
                const now = Date.now();
                for (let i = 0; i < 10; i++) {
                    const id = `LOWR-${i}`;
                    st.customWords.push({
                        id, s: 1, n: 8000 + i, w: `lowrcard${i}`,
                        ipa: '', pos: '動詞', ph: '', m: `低想起${i}`, rel: '', mk: '', dt: [], b: 'B8001-8050'
                    });
                    st.cards[id] = {
                        st: 'review', step: 2, iv: 1, ef: 2.3,
                        fsrsS: 1.0, fsrsD: 5.0, reps: 2, lapses: 0,
                        streakFast: 0, lastGrade: 'ok',
                        lastReviewTs: now - 30 * 86400000,
                        due: past30, dueTs: 0, note: ''
                    };
                }
                for (let i = 0; i < 75; i++) {
                    const id = `HIGHR-${i}`;
                    st.customWords.push({
                        id, s: 1, n: 8100 + i, w: `highrcard${i}`,
                        ipa: '', pos: '動詞', ph: '', m: `高想起${i}`, rel: '', mk: '', dt: [], b: 'B8101-8150'
                    });
                    st.cards[id] = {
                        st: 'review', step: 3, iv: 10, ef: 2.4,
                        fsrsS: 10.0, fsrsD: 5.0, reps: 3, lapses: 0,
                        streakFast: 0, lastGrade: 'ok',
                        lastReviewTs: now - 10 * 86400000,
                        due: today, dueTs: 0, note: ''
                    };
                }
                st.adaptiveApplied = false;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [today, past30],
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")

        assert s.page.locator("#statDue").inner_text().strip() == "85"
        due_sub = s.page.locator("#statDueSub").inner_text()
        assert "想起確率降順" in due_sub and "バックログ" in due_sub, f"Unexpected #statDueSub: {due_sub!r}"
        backlog_badge = s.page.locator("[data-testid='backlog-sort-badge']")
        assert backlog_badge.is_visible() and "想起確率降順" in backlog_badge.inner_text()

        s.page.locator("#startSessionBtn").click()
        first_headwords = []
        for _ in range(6):
            hw = s.page.locator("#studyCardArea .headword").inner_text().strip()
            first_headwords.append(hw)
            s.page.locator("#revealBtn").click()
            s.page.locator("#gradeOk").click()
            s.page.wait_for_timeout(15)
        assert all(hw.startswith("highrcard") for hw in first_headwords), (
            f"Expected Descending Retrievability to present high-R cards before 30d-overdue low-R cards, got {first_headwords}"
        )
        s.assert_no_errors()

    # 3. #7 Hidden MCQ ja before choice + Loop MCQ miss retry
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        pack = load_fixture_json("synthetic_ai_pack.json")
        stem_to_item = {c["stem"].split("(")[0].strip()[:24]: c for c in pack["cloze"]}

        def _match_cloze_item(stem_text: str) -> dict:
            for prefix, item in stem_to_item.items():
                if prefix in stem_text:
                    return item
            raise AssertionError(f"Could not match MCQ stem {stem_text!r} against synthetic_ai_pack.json")

        def _click_choice_text(target_text: str) -> None:
            btns = s.page.locator("#mcqChoicesGrid button[data-cidx]")
            for idx in range(btns.count()):
                opt_text = btns.nth(idx).locator("span").nth(1).inner_text().strip()
                if opt_text == target_text:
                    btns.nth(idx).click()
                    return
            raise AssertionError(f"Choice {target_text!r} not found in MCQ grid")

        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "ext_cloze")
        select_loop_level(s.page, "all")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        select_loop_size(s.page, 10)
        retry_chk = s.page.locator("#loopMcqRetryChk")
        assert retry_chk.is_visible() and retry_chk.is_checked(), "#loopMcqRetryChk should default to checked"
        start_loop_session(s.page)

        # Card 1: pre-choice ja is hidden; opt-in hint button reveals it
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        stem1 = s.page.locator(".mcq-stem-en").inner_text()
        item1 = _match_cloze_item(stem1)
        assert s.page.locator(".mcq-stem-ja").count() == 0, "MCQ .mcq-stem-ja must be hidden before choice"
        assert item1["ja"] not in s.page.locator(".mcq-stem-box").inner_text()
        hint_btn = s.page.locator("[data-testid='mcq-ja-hint-btn']")
        assert hint_btn.is_visible()
        hint_btn.click()
        stem_ja = s.page.locator("[data-testid='mcq-stem-ja']")
        stem_ja.wait_for(state="visible")
        assert item1["ja"] in stem_ja.inner_text()
        _click_choice_text(item1["choices"][item1["answer"]])
        s.page.locator("#mcqNextBtn").wait_for(state="visible")
        s.page.locator("#mcqNextBtn").click()

        # Card 2: deliberately click a WRONG choice -> verify feedback ja, B2 pause/resume guard, and retry card later
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        assert s.page.locator(".mcq-stem-ja").count() == 0
        stem2 = s.page.locator(".mcq-stem-en").inner_text()
        item2 = _match_cloze_item(stem2)
        correct2 = item2["choices"][item2["answer"]]
        wrong2 = next(c for c in item2["choices"] if c != correct2)
        assert item2["ja"] not in s.page.locator(".mcq-stem-box").inner_text()
        _click_choice_text(wrong2)
        fb_ja = s.page.locator("[data-testid='mcq-feedback-ja']")
        fb_ja.wait_for(state="visible")
        assert item2["ja"] in fb_ja.inner_text()

        done_after_miss = _sum_daily_done(s.page)
        s.page.locator("#mcqPauseBtn").click()
        s.page.locator("#loopStartBtn").click()
        s.page.locator("#mcqNextBtn").wait_for(state="visible")
        assert _sum_daily_done(s.page) == done_after_miss, "B2 violation: pause/resume after MCQ miss double-graded"
        s.page.locator("#mcqNextBtn").click()

        # Advance through deck answering correctly until the missed word's retry card surfaces
        saw_retry = False
        for _ in range(15):
            grid = s.page.locator("#mcqChoicesGrid")
            if grid.count() == 0 or not grid.is_visible():
                break
            cur_stem = s.page.locator(".mcq-stem-en").inner_text()
            cur_item = _match_cloze_item(cur_stem)
            if s.page.locator("[data-testid='mcq-retry-badge']").count() > 0:
                saw_retry = True
                assert cur_item["id"] == item2["id"], (
                    f"Expected retry card for missed item {item2['id']}, got {cur_item['id']}"
                )
                assert s.page.locator(".mcq-stem-ja").count() == 0, "Retry MCQ must also hide ja before choice"
                _click_choice_text(cur_item["choices"][cur_item["answer"]])
                s.page.locator("[data-testid='mcq-feedback-ja']").wait_for(state="visible")
                s.page.locator("#mcqNextBtn").click()
                break
            _click_choice_text(cur_item["choices"][cur_item["answer"]])
            s.page.locator("#mcqNextBtn").click()
        assert saw_retry, f"Expected [data-testid='mcq-retry-badge'] retry card for missed MCQ {item2['id']}"

        # Also check Study MCQ hides ja before choice and shows feedback ja after choice
        if s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        today = _local_today_offsets(s.page, [0])[0]
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.cards['SYN-S1-01'] = {
                    st: 'review', step: 3, iv: 8, ef: 2.3, fsrsS: 8.5, fsrsD: 5.0,
                    reps: 3, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 8 * 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyMcqChoicesGrid").wait_for(state="visible")
        assert s.page.locator(".mcq-stem-ja").count() == 0, "Study MCQ must hide .mcq-stem-ja before choice"
        s.page.locator("[data-testid='mcq-ja-hint-btn']").click()
        s.page.locator("[data-testid='mcq-stem-ja']").wait_for(state="visible")
        s.page.locator("#studyMcqChoicesGrid .mcq-btn").first.click()
        s.page.locator("[data-testid='mcq-feedback-ja']").wait_for(state="visible")
        s.assert_no_errors()

    # 4. #8 Unified Leech (LEECH_THRESHOLD=3) auto-suspend & Workshop release, Synonyms post-acq framing, Study interleaving
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        today = _local_today_offsets(s.page, [0])[0]

        # 4a. Seed lapses=2 card -> grade #gradeX -> lapses===3, leechSuspended===true, hidden from due, Explorer/Schedule/Workshop release
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k] = { ...st.cards[k], st: 'new', due: '2099-12-31', dueTs: 0 };
                }
                st.cards['SYN-S1-01'] = {
                    st: 'review', step: 1, iv: 1, ef: 2.1, fsrsS: 1.5, fsrsD: 6.0,
                    reps: 2, lapses: 2, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = false;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        assert s.page.locator("#statDue").inner_text().strip() == "1"

        s.page.locator("#startSessionBtn").click()
        assert "🩸 Leech" not in s.page.locator("#studyCardArea").inner_text()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeX").click()

        card_after_x = read_local_state(s.page)["cards"]["SYN-S1-01"]
        assert card_after_x["lapses"] == 3, f"Expected lapses===3, got {card_after_x['lapses']}"
        assert card_after_x["leechSuspended"] is True, f"Expected leechSuspended===true, got {card_after_x}"

        assert s.page.locator("#statDue").inner_text().strip() == "0", "Suspended Leech must be removed from getTotalDueCount/#statDue"
        ws_btn = s.page.locator("[data-testid='leech-workshop-btn']")
        assert ws_btn.is_visible(), "Expected [data-testid='leech-workshop-btn'] on Study standby"

        # Verify Explorer #filterStatus 'leech' surfaces lapses=3 card (unified from old >=4)
        switch_tab(s.page, "explorer")
        s.page.locator("#filterStatus").select_option("leech")
        s.page.wait_for_timeout(120)
        exp_txt = s.page.locator("#wordList").inner_text()
        assert "discuss" in exp_txt and "退避中" in exp_txt, (
            f"Expected Explorer 'leech' filter to surface lapses=3 suspended card 'discuss', got: {exp_txt[:200]}"
        )

        # Verify Schedule Leech list & Workshop button
        switch_tab(s.page, "schedule")
        sch_txt = s.page.locator("#fsrsLeechList").inner_text()
        assert "discuss" in sch_txt and "退避中" in sch_txt
        assert not s.page.locator("[data-testid='schedule-leech-workshop-btn']").is_disabled()

        # Verify #tab-synonyms has 'learned' pill & post-acquisition discrimination framing
        switch_tab(s.page, "synonyms")
        syn_header_txt = s.page.locator("#tab-synonyms").inner_text()
        assert "既習後" in syn_header_txt and "弁別" in syn_header_txt
        learned_pill = s.page.locator("#synCatBar button[data-cat='learned']")
        assert learned_pill.count() == 1 and learned_pill.is_visible()
        learned_pill.click()
        syn_list_txt = s.page.locator("#synGroupList").inner_text()
        assert "議論・伝達系の動詞" in syn_list_txt
        assert "既習 1 / 4語" in s.page.locator("[data-testid='syn-learned-badge']").first.inner_text()

        # Open Hook Workshop via Study standby button and release the Leech
        switch_tab(s.page, "study")
        s.page.locator("[data-testid='leech-workshop-btn']").click()
        s.page.locator("#tab-loop.active").wait_for(state="visible")
        s.page.locator("#hwInKn").wait_for(state="visible")
        assert s.page.locator("[data-testid='leech-suspended-banner']").is_visible()
        rel_btn = s.page.locator("[data-testid='release-leech-btn']")
        assert rel_btn.is_visible()
        rel_btn.click()

        card_released = read_local_state(s.page)["cards"]["SYN-S1-01"]
        assert card_released["leechSuspended"] is False
        assert card_released.get("leechReleasedAtLapses") == 3

        switch_tab(s.page, "study")
        assert s.page.locator("#statDue").inner_text().strip() == "1", (
            "Releasing Leech in Hook Workshop must restore card to today's due count"
        )
        assert s.page.locator("[data-testid='leech-workshop-btn']").count() == 0
        if s.page.locator("#eResume").is_visible():
            s.page.locator("#eResume").click()
        assert "既習後" in s.page.locator("#goSynBeforeStart").inner_text()

        # 4b. Study auto queue interleaves to avoid back-to-back same verb-family collisions
        dates = _local_today_offsets(s.page, [0, -10])
        today_d, past10 = dates[0], dates[-10]
        s.page.evaluate(
            """([todayD, past10]) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                const ts = Date.now() - 86400000;
                // 3 transitive_trap cards with higher overdueRatio (due -10d, iv 1)
                for (const id of ['SYN-S1-01', 'SYN-S1-02', 'SYN-S1-03']) {
                    st.cards[id] = {
                        st: 'review', step: 1, iv: 1, ef: 2.3, fsrsS: 2.0, fsrsD: 5.0,
                        reps: 1, lapses: 0, streakFast: 0, lastGrade: 'ok', lastReviewTs: ts,
                        due: past10, dueTs: 0, note: ''
                    };
                }
                // 3 distinct-family cards with lower overdueRatio (due today, iv 1)
                for (const id of ['SYN-S1-05', 'SYN-S1-11', 'SYN-S1-12']) {
                    st.cards[id] = {
                        st: 'review', step: 1, iv: 1, ef: 2.3, fsrsS: 2.0, fsrsD: 5.0,
                        reps: 1, lapses: 0, streakFast: 0, lastGrade: 'ok', lastReviewTs: ts,
                        due: todayD, dueTs: 0, note: ''
                    };
                }
                st.adaptiveApplied = false;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [today_d, past10],
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        vt_words = {"discuss", "approach", "resemble"}
        presented_words = []
        for _ in range(4):
            hw = s.page.locator("#studyCardArea .headword").inner_text().strip().split()[0].lower()
            presented_words.append(hw)
            s.page.locator("#revealBtn").click()
            s.page.locator("#gradeOk").click()
            s.page.wait_for_timeout(15)
        for i in range(len(presented_words) - 1):
            assert not (presented_words[i] in vt_words and presented_words[i + 1] in vt_words), (
                f"Study auto queue failed to interleave transitive_trap cards: {presented_words}"
            )
        s.assert_no_errors()


def test_T1_54_phase3_learning_efficiency_improvements(env: TestEnv) -> None:
    """Phase 3 (#10, #11, #12, #13, #14): context variation, hypercorrection, Leech 1-line generation, vocalization prompt, and sleep 2-split routine."""

    def _local_today_offsets(page, offsets: list[int]) -> dict[int, str]:
        raw = page.evaluate(
            """(offs) => {
                const res = {};
                for (const off of offs) {
                    const d = new Date();
                    d.setHours(0, 0, 0, 0);
                    d.setDate(d.getDate() + off);
                    res[off] = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                }
                return res;
            }""",
            offsets,
        )
        return {int(k): v for k, v in raw.items()}

    # 1. #10 Context variation (cycling, ctxIdx/lastClozeId persistence, multi-cloze non-repeat, pre-reveal cloze masking)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))

        today = _local_today_offsets(s.page, [0])[0]
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.cards['SYN-S1-01'] = {
                    st: 'review', step: 1, iv: 1, ef: 2.3, fsrsS: 1.5, fsrsD: 5.0,
                    reps: 1, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = false;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()

        # Pre-reveal: context badge/button must NOT be visible
        assert not s.page.locator("[data-testid='context-variant-badge']").is_visible(), (
            "Context variant badge must be hidden before reveal"
        )
        s.page.locator("#revealBtn").click()

        badge = s.page.locator("[data-testid='context-variant-badge']")
        cycle_btn = s.page.locator("[data-testid='cycle-context-btn']")
        badge.wait_for(state="visible")
        assert cycle_btn.is_visible()
        phrase_before = s.page.locator("#studyContextBoxWrap .phrase-en").inner_text().strip()
        assert "discuss the urban policy" in phrase_before

        cycle_btn.click()
        phrase_after = s.page.locator("#studyContextBoxWrap .phrase-en").inner_text().strip()
        assert phrase_after != phrase_before, (
            f"Expected cycle-context-btn to switch displayed phrase, got {phrase_after!r}"
        )
        assert "harbor budget" in phrase_after
        assert "2/" in badge.inner_text()
        # Cycling context in-place must NOT mutate c.ctxIdx before grading
        assert read_local_state(s.page)["cards"]["SYN-S1-01"].get("ctxIdx", 0) == 0

        # Grading commits ctxIdx increment
        s.page.locator("#gradeOk").click()
        assert read_local_state(s.page)["cards"]["SYN-S1-01"].get("ctxIdx") == 1

        # Pre-reveal cloze mode masks target word (zero spoiler) across both word-blank & prep-blank ext_cloze contexts
        s.page.evaluate(
            """() => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                st.cards['SYN-S1-01'].ctxIdx = 1; // SYN-Q-01 (discuss)
                st.cards['SYN-S1-05'].ctxIdx = 1; // SYN-Q-02 (apologize + prep blank)
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#modeBar button[data-mode='cloze']").click()
        s.page.locator("#startSessionBtn").click()

        # Card 1: discuss (ctxIdx=1 -> SYN-Q-01)
        cloze_txt_1 = s.page.locator("#studyCardArea .word-stage").inner_text().lower()
        assert "harbor budget" in cloze_txt_1, f"Expected AI cloze context on cloze front, got: {cloze_txt_1}"
        assert "discuss" not in cloze_txt_1, f"Spoiler leak on pre-reveal cloze for discuss: {cloze_txt_1}"
        assert s.page.locator("#studyCardArea .cloze-blank").count() >= 1

        # Advance through cards 1..4 to reach SYN-S1-05 (apologize, ctxIdx=1 -> SYN-Q-02)
        for _ in range(4):
            s.page.locator("#revealBtn").click()
            s.page.locator("#gradeOk").click()
            s.page.wait_for_timeout(15)
        cloze_txt_5 = s.page.locator("#studyCardArea .word-stage").inner_text().lower()
        assert "apologiz" not in cloze_txt_5, (
            f"Pre-reveal cloze leaked target word 'apologize' from ext_cloze prep-blank stem: {cloze_txt_5}"
        )
        assert s.page.locator("#studyCardArea .cloze-blank").count() >= 1
        s.page.locator("#focusExitBtn").click()

        # Multi-cloze word (SYN-S1-09 'enable': SYN-Q-04 + SYN-Q-10) avoids repeating lastClozeId across MCQ commits
        def _seed_enable_mcq(ctx_idx: int, last_cid: str) -> None:
            s.page.evaluate(
                """([today, ctxIdx, lastCid]) => {
                    const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                    for (const k of Object.keys(st.cards)) {
                        st.cards[k].due = '2099-12-31';
                        st.cards[k].dueTs = 0;
                    }
                    st.cards['SYN-S1-09'] = {
                        st: 'review', step: 3, iv: 8, ef: 2.3, fsrsS: 8.5, fsrsD: 5.0,
                        reps: 3, lapses: 0, streakFast: 0, lastGrade: 'ok',
                        lastReviewTs: Date.now() - 8 * 86400000, due: today, dueTs: 0,
                        note: '', ctxIdx: ctxIdx, ...(lastCid ? { lastClozeId: lastCid } : {})
                    };
                    st.adaptiveApplied = true;
                    localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
                }""",
                [today, ctx_idx, last_cid],
            )
            s.page.reload(wait_until="domcontentloaded")
            s.page.locator("#tab-study.active").wait_for(state="visible")

        _seed_enable_mcq(0, "")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyMcqChoicesGrid").wait_for(state="visible")
        stem_1 = s.page.locator(".mcq-stem-en").inner_text().strip()
        s.page.locator("#studyMcqChoicesGrid .mcq-btn").first.click()
        s.page.locator("#gradeOk").click()

        card_after_1 = read_local_state(s.page)["cards"]["SYN-S1-09"]
        assert card_after_1.get("ctxIdx") == 1
        first_cloze_id = card_after_1.get("lastClozeId", "")
        assert first_cloze_id in ("SYN-Q-04", "SYN-Q-10"), f"Expected recorded lastClozeId, got {card_after_1}"

        _seed_enable_mcq(card_after_1["ctxIdx"], first_cloze_id)
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyMcqChoicesGrid").wait_for(state="visible")
        stem_2 = s.page.locator(".mcq-stem-en").inner_text().strip()
        assert stem_2 != stem_1, (
            f"Multi-cloze MCQ repeated the same stem for SYN-S1-09 (lastClozeId={first_cloze_id}): {stem_1!r}"
        )
        s.assert_no_errors()

    # 2. #11 Hypercorrection detection, hint/slow guards, Loop summary, and #sumRetestHyperBtn
    clock_helper = """
    (() => {
        window.__clockOffset = 0;
        const origPerfNow = performance.now.bind(performance);
        const origDateNow = Date.now.bind(Date);
        performance.now = () => origPerfNow() + window.__clockOffset;
        Date.now = () => origDateNow() + window.__clockOffset;
    })();
    """
    with env.new_session(init_script=clock_helper) as s:
        boot_with_synthetic(s.page, s.base_url)
        pack = load_fixture_json("synthetic_ai_pack.json")
        bundle = load_fixture_json("synthetic_bundle.json")
        wid_to_word = {w["id"]: w for w in bundle["words"]}
        stem_to_item = {c["stem"].split("(")[0].strip()[:24]: c for c in pack["cloze"]}

        def _match_cloze(stem_txt: str) -> dict:
            for pref, item in stem_to_item.items():
                if pref in stem_txt:
                    return item
            raise AssertionError(f"Unmatched stem: {stem_txt!r}")

        def _click_choice(target_text: str) -> None:
            btns = s.page.locator("#mcqChoicesGrid button[data-cidx]")
            for idx in range(btns.count()):
                if btns.nth(idx).locator("span").nth(1).inner_text().strip() == target_text:
                    btns.nth(idx).click()
                    return
            raise AssertionError(f"Choice {target_text!r} not found")

        switch_tab(s.page, "loop")
        upload_ai_pack(s.page, fixture_path("synthetic_ai_pack.json"))
        select_loop_target(s.page, "ext_cloze")
        select_loop_level(s.page, "common")  # 4 items: SYN-Q-01..SYN-Q-04
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "mcq")
        select_loop_size(s.page, 10)
        assert s.page.locator("#loopTimerChk").is_checked()
        assert s.page.locator("#loopAutoHintIntervalSel").count() == 0
        s.page.locator("#tab-loop [data-testid='manual-hint-note']").wait_for(state="visible")
        start_loop_session(s.page)

        # Q1: Immediate WRONG without hint -> Hypercorrection banner + hyperError: true in latLog
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        item1 = _match_cloze(s.page.locator(".mcq-stem-en").inner_text())
        wrong1 = next(ch for ch in item1["choices"] if ch != item1["choices"][item1["answer"]])
        _click_choice(wrong1)
        banner1 = s.page.locator("[data-testid='hypercorrection-banner']")
        banner1.wait_for(state="visible")
        assert wrong1 in banner1.inner_text() and item1["choices"][item1["answer"]] in banner1.inner_text()
        st_q1 = read_local_state(s.page)
        assert st_q1["latLog"][item1["wid"]][-1].get("hyperError") is True, (
            f"Expected hyperError: true in latLog for {item1['wid']}, got {st_q1['latLog']}"
        )
        assert st_q1["cards"][item1["wid"]].get("lastClozeId") == item1["id"]
        assert st_q1["cards"][item1["wid"]].get("ctxIdx", 0) >= 1
        s.page.locator("#mcqNextBtn").click()

        # Q2: Click [data-testid="mcq-ja-hint-btn"] first, then WRONG -> NO hypercorrection banner
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        item2 = _match_cloze(s.page.locator(".mcq-stem-en").inner_text())
        s.page.locator("[data-testid='mcq-ja-hint-btn']").click()
        wrong2 = next(ch for ch in item2["choices"] if ch != item2["choices"][item2["answer"]])
        _click_choice(wrong2)
        s.page.locator("#mcqNextBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='hypercorrection-banner']").count() == 0, (
            "Hypercorrection banner must NOT trigger when hint was used"
        )
        assert not read_local_state(s.page)["latLog"][item2["wid"]][-1].get("hyperError")
        s.page.locator("#mcqNextBtn").click()

        # Q3: Slow WRONG (advance virtual clock > 5s fast threshold) -> NO hypercorrection banner
        s.page.locator("#mcqChoicesGrid").wait_for(state="visible")
        item3 = _match_cloze(s.page.locator(".mcq-stem-en").inner_text())
        s.page.evaluate("() => { window.__clockOffset += 6500; }")
        wrong3 = next(ch for ch in item3["choices"] if ch != item3["choices"][item3["answer"]])
        _click_choice(wrong3)
        s.page.locator("#mcqNextBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='hypercorrection-banner']").count() == 0, (
            "Hypercorrection banner must NOT trigger when ms > th.fast"
        )
        assert not read_local_state(s.page)["latLog"][item3["wid"]][-1].get("hyperError")
        s.page.locator("#mcqNextBtn").click()

        # Finish Q4 and any retry cards correctly to reach Loop Summary
        for _ in range(15):
            grid = s.page.locator("#mcqChoicesGrid")
            if grid.count() == 0 or not grid.is_visible():
                break
            cur_item = _match_cloze(s.page.locator(".mcq-stem-en").inner_text())
            _click_choice(cur_item["choices"][cur_item["answer"]])
            s.page.locator("#mcqNextBtn").wait_for(state="visible")
            s.page.locator("#mcqNextBtn").click()
            s.page.wait_for_timeout(20)

        sum_badge = s.page.locator("[data-testid='summary-hyper-badge']")
        sum_sec = s.page.locator("[data-testid='summary-hyper-section']")
        retest_btn = s.page.locator("#sumRetestHyperBtn")
        sum_badge.wait_for(state="visible")
        sum_sec.wait_for(state="visible")
        assert retest_btn.is_visible()
        assert "1件" in sum_badge.inner_text()
        hyper_word = wid_to_word[item1["wid"]]["w"]
        non_hyper_word2 = wid_to_word[item2["wid"]]["w"]
        assert hyper_word in sum_sec.inner_text()
        assert non_hyper_word2 not in sum_sec.inner_text()

        # Verify 390px mobile layout has zero horizontal overflow on summary hyper section
        s.page.set_viewport_size({"width": 390, "height": 844})
        s.page.wait_for_timeout(60)
        assert s.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        s.page.set_viewport_size({"width": 1280, "height": 860})

        retest_btn.click()
        s.page.locator("#loopStartBtn").wait_for(state="visible")
        assert "高確信ミス" in s.page.locator("#loopCardArea").inner_text()
        s.page.locator("#loopStartBtn").click()
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        assert wid_to_word[item1["wid"]]["m"] in s.page.locator("#loopCardArea").inner_text()
        s.assert_no_errors()

    # 3. #12 Leech Hook Workshop 1-line generation & non-blocking skip
    with env.new_session(viewport={"width": 390, "height": 844}) as s:
        boot_with_synthetic(s.page, s.base_url)
        s.page.evaluate(
            """() => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k] = { ...st.cards[k], st: 'new', due: '2099-12-31', dueTs: 0 };
                }
                for (const wid of ['SYN-S1-01', 'SYN-S1-02']) {
                    st.cards[wid] = {
                        st: 'relearning', step: 0, iv: 1, ef: 1.9, fsrsS: 0.8, fsrsD: 6.5,
                        reps: 3, lapses: 3, leechSuspended: true, streakFast: 0,
                        lastGrade: 'x', lastReviewTs: Date.now() - 86400000,
                        due: '2099-12-31', dueTs: 0, note: ''
                    };
                }
                st.userHooks = {};
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")

        ws_btn = s.page.locator("[data-testid='leech-workshop-btn']")
        ws_btn.wait_for(state="visible")
        ws_btn.click()
        s.page.locator("#tab-loop.active").wait_for(state="visible")

        cue = s.page.locator("[data-testid='leech-generation-cue']")
        cue.wait_for(state="visible")
        assert cue.get_attribute("data-state") == "prompt"
        assert s.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        s.page.locator("[data-testid='leech-quick-gen-input']").fill("GEN_HOOK_DISCUSS_1LINE")
        s.page.locator("[data-testid='leech-gen-save-btn']").click()
        assert cue.get_attribute("data-state") == "done"

        st_saved = read_local_state(s.page)
        assert st_saved["cards"]["SYN-S1-01"]["note"] == "GEN_HOOK_DISCUSS_1LINE"
        assert st_saved["userHooks"]["SYN-S1-01"]["mn"] == "GEN_HOOK_DISCUSS_1LINE"

        # Advance to 2nd Leech word (unfilled) and test non-blocking skip
        s.page.locator("#hwNextBtn").click()
        cue2 = s.page.locator("[data-testid='leech-generation-cue']")
        cue2.wait_for(state="visible")
        assert cue2.get_attribute("data-state") == "prompt"
        s.page.locator("[data-testid='leech-gen-skip-btn']").click()
        s.page.locator("#sumNextSetBtn").wait_for(state="visible")
        assert read_local_state(s.page)["cards"]["SYN-S1-02"]["note"] == ""
        s.assert_no_errors()

    # 4. #13 Vocalization / Shadowing prompt (post-reveal only, speakSequence spy, autoAudio compliance, toggle OFF)
    speech_spy = """
    (() => {
        window.__spokenCalls = [];
        const fakeSynth = {
            cancel: () => {},
            speak: (u) => { window.__spokenCalls.push(u && u.text ? String(u.text) : String(u)); },
            getVoices: () => []
        };
        try {
            Object.defineProperty(window, 'speechSynthesis', { value: fakeSynth, configurable: true });
        } catch (e) {}
    })();
    """
    with env.new_session(init_script=speech_spy) as s:
        boot_with_synthetic(s.page, s.base_url)
        assert not s.page.locator("#autoAudioChk").is_checked()

        # Study free_recall
        s.page.locator("#modeBar button[data-mode='free_recall']").click()
        study_chk = s.page.locator("#vocalPromptChk")
        assert study_chk.is_visible() and study_chk.is_checked()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='vocal-prompt']").count() == 0, (
            "Vocal prompt must NOT appear before reveal in Study free_recall"
        )

        s.page.evaluate("() => { window.__spokenCalls = []; }")
        s.page.locator("#revealBtn").click()
        vocal = s.page.locator("[data-testid='vocal-prompt']")
        vocal.wait_for(state="visible")
        # T3-06 compliance: unchecked #autoAudioChk must NOT auto-speak on reveal
        assert s.page.evaluate("() => window.__spokenCalls") == []

        shadow_btn = s.page.locator("[data-testid='shadow-play-btn']")
        shadow_btn.click()
        spoken = s.page.evaluate("() => window.__spokenCalls")
        assert len(spoken) >= 2 and "discuss" in spoken[0].lower() and "urban policy" in spoken[1].lower(), (
            f"Expected speakSequence with pattern/word & phrase, got {spoken}"
        )
        s.page.locator("#focusExitBtn").click()

        # Loop ja2en
        switch_tab(s.page, "loop")
        select_loop_mode(s.page, "single")
        select_loop_focus(s.page, "ja2en")
        select_loop_target(s.page, "stage_batch")
        s.page.locator("#loopStageSel").select_option("1")
        s.page.locator("#loopRangeFrom").fill("1")
        s.page.locator("#loopRangeTo").fill("1")
        s.page.locator("#loopApplyRangeBtn").click()
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='vocal-prompt']").count() == 0, (
            "Vocal prompt must NOT appear before reveal in Loop ja2en"
        )
        s.page.evaluate("() => { window.__spokenCalls = []; }")
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfAnsArea [data-testid='vocal-prompt']").wait_for(state="visible")
        assert s.page.evaluate("() => window.__spokenCalls") == []
        s.page.locator("#lfShadowBtn").click()
        spoken_loop = s.page.evaluate("() => window.__spokenCalls")
        assert len(spoken_loop) >= 2 and "discuss" in spoken_loop[0].lower()

        # Uncheck vocalPrompt toggle -> prompt hidden on reveal
        s.page.locator("#lfPauseBtn").click()
        loop_chk = s.page.locator("#loopVocalPromptChk")
        loop_chk.uncheck()
        assert read_local_state(s.page).get("vocalPrompt") is False
        start_loop_session(s.page)
        s.page.locator("#lfRevealBtn").click()
        s.page.locator("#lfAnsArea").wait_for(state="visible")
        assert s.page.locator("[data-testid='vocal-prompt']").count() == 0, (
            "Vocal prompt must stay hidden when vocalPrompt toggle is unchecked"
        )
        s.assert_no_errors()

    # 5. #14 Sleep 2-split routine & byPeriod stats + yesterday morning retest launch
    with env.new_session(viewport={"width": 390, "height": 844}) as s:
        boot_with_synthetic(s.page, s.base_url)
        dates = _local_today_offsets(s.page, [0, -1])
        today, yesterday = dates[0], dates[-1]

        # Grade one card in Study -> verify daily[today].byPeriod + legacy fields
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        st_daily = read_local_state(s.page)["daily"][today]
        assert st_daily["done"] >= 1 and st_daily["ok"] >= 1
        assert "tri" in st_daily and "x" in st_daily
        bp = st_daily.get("byPeriod", {})
        assert set(bp.keys()) == {"morning", "daytime", "night"}, f"Unexpected byPeriod keys: {bp}"
        assert sum(bp[p]["done"] for p in ("morning", "daytime", "night")) == st_daily["done"]
        assert sum(bp[p]["ok"] for p in ("morning", "daytime", "night")) == st_daily["ok"]

        # Seed a yesterday-introduced word ('SYN-S1-05' apologize), check #tab-schedule & launch morning retest
        s.page.evaluate(
            """(yesterday) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                    delete st.cards[k].introducedOn;
                }
                st.cards['SYN-S1-05'] = {
                    st: 'learning', step: 1, iv: 1, ef: 2.3, fsrsS: 0.4, fsrsD: 5.0,
                    reps: 1, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 86400000, due: '2099-12-31', dueTs: 0,
                    introducedOn: yesterday, note: ''
                };
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            yesterday,
        )
        s.page.reload(wait_until="domcontentloaded")
        switch_tab(s.page, "schedule")

        routine_card = s.page.locator("[data-testid='sleep-routine-card']")
        guide_banner = s.page.locator("[data-testid='sleep-guide-banner']")
        period_stats = s.page.locator("[data-testid='sleep-period-stats']")
        retest_yest_btn = s.page.locator("[data-testid='morning-retest-btn']")
        routine_card.wait_for(state="visible")
        assert guide_banner.is_visible() and len(guide_banner.inner_text().strip()) > 0
        assert period_stats.is_visible()
        stats_txt = period_stats.inner_text()
        assert "朝" in stats_txt and "昼" in stats_txt and "夜" in stats_txt
        assert not retest_yest_btn.is_disabled()
        assert "1語" in retest_yest_btn.inner_text()
        assert s.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        retest_yest_btn.click()
        s.page.locator("#tab-study.active").wait_for(state="visible")
        assert "翌朝再テスト" in s.page.locator("#studyCardArea").inner_text()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        assert "apologize" in s.page.locator("#studyCardArea .headword").inner_text().lower()
        s.assert_no_errors()


def test_T1_55_concrete_pat_cloze_and_recall_variations(env: TestEnv) -> None:
    """Concrete sentence/phrase pat_cloze priority, abstract schema reveal, and typed recall variation tolerance."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # 1. Configure a verb with phrase + passive pattern ('be absorbed in A') at Lv.1 (reps=2, fsrsS=2.2)
        s.page.evaluate(
            """() => {
                const d = new Date();
                d.setHours(0, 0, 0, 0);
                const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [
                    {
                        id: 'CUSTOM-ABSORB', s: 1, n: 9601, w: 'absorb',
                        ipa: '', pos: '動詞',
                        ph: 'be absorbed in reading（読書に没頭している）',
                        m: 'を吸収する；に没頭している',
                        pt: ['be absorbed in A ＝ Aに没頭している', 'absorb A into B ＝ AをBに吸収する'],
                        rel: '', mk: '', dt: [], b: 'B9601-9650'
                    },
                    {
                        id: 'CUSTOM-NOPH', s: 1, n: 9602, w: 'rely',
                        ipa: '', pos: '動詞', ph: '',
                        m: '頼る',
                        pt: ['rely on A ＝ Aに頼る'],
                        rel: '', mk: '', dt: [], b: 'B9601-9650'
                    }
                ];
                for (const wid of ['CUSTOM-ABSORB', 'CUSTOM-NOPH']) {
                    st.cards[wid] = {
                        st: 'review', step: 2, iv: 2, ef: 2.3, fsrsS: 2.2, fsrsD: 5.0,
                        reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                        lastReviewTs: Date.now() - 2 * 86400000, due: today, dueTs: 0, note: ''
                    };
                }
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()

        # First card: concrete phrase preposition cloze for 'absorb' -> 'be absorbed [ ____ ] reading'
        concrete = s.page.locator("[data-testid='pat-cloze-concrete']")
        concrete.wait_for(state="visible")
        assert "absorbed" in concrete.inner_text()

        # Type 'IN' (uppercase) -> exact match, and answer area shows abstract pattern schema
        inp = s.page.locator("[data-testid='typed-recall-input']")
        inp.fill("IN")
        inp.press("Enter")
        fb = s.page.locator("[data-testid='typed-recall-feedback']")
        fb.wait_for(state="visible")
        assert fb.get_attribute("data-status") == "exact"
        assert "正解の型" in s.page.locator("#answerArea").inner_text()

        # Timer pacing: even after 3s on pat_cloze, Easy/Good is recommended (not Hard)
        assert "recommended" not in (s.page.locator("#gradeTri").get_attribute("class") or "").split()

        # Advance to second card (no phrase -> abstract pat_cloze fallback for 'rely')
        s.page.locator("#gradeOk").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='pat-cloze-concrete']").count() == 0

        # Full-width + placeholder variation: 'ｏｎ　Ｏ' should match 'rely on A'
        inp2 = s.page.locator("[data-testid='typed-recall-input']")
        inp2.fill("ｏｎ　Ｏ")
        inp2.press("Enter")
        fb2 = s.page.locator("[data-testid='typed-recall-feedback']")
        fb2.wait_for(state="visible")
        assert fb2.get_attribute("data-status") == "exact"
        s.assert_no_errors()


def test_T1_56_per_question_hints_and_single_primary_abstract_pat(env: TestEnv) -> None:
    """Per-question tailored hints (concrete prep & abstract), Option C single primary abstract pattern, and custom AI ext_cloze hints priority."""

    def _seed_single_custom_lv1(page, word_obj: dict) -> None:
        page.evaluate(
            """(wordObj) => {
                const d = new Date();
                d.setHours(0, 0, 0, 0);
                const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [wordObj];
                st.cards[wordObj.id] = {
                    st: 'review', step: 2, iv: 2, ef: 2.3, fsrsS: 2.2, fsrsD: 5.0,
                    reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 2 * 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            word_obj,
        )
        page.reload(wait_until="domcontentloaded")
        page.locator("#tab-study.active").wait_for(state="visible")

    def _click_all_manual_hints(page, expected_steps: int) -> tuple[list[str], list[str]]:
        buttons = page.locator("#studyHintsHost button[data-hstep]")
        assert buttons.count() == expected_steps, (
            f"Expected {expected_steps} manual hint buttons, got {buttons.count()}"
        )
        assert page.locator("#studyHintsHost .step-hint-item").count() == 0, (
            "Manual hints must stay hidden before clicking"
        )
        btn_labels: list[str] = []
        for step in range(1, expected_steps + 1):
            btn = page.locator(f"#studyHintsHost button[data-hstep='{step}']")
            btn.wait_for(state="visible")
            assert not btn.is_disabled(), f"Hint button step {step} should be enabled"
            if step < expected_steps:
                assert page.locator(f"#studyHintsHost button[data-hstep='{step + 1}']").is_disabled(), (
                    f"Hint button step {step + 1} must stay disabled before step {step} is clicked"
                )
            btn_labels.append(btn.inner_text().strip())
            btn.click()
            assert page.locator("#studyHintsHost .step-hint-item").count() == step, (
                f"Expected {step} hint item(s) after clicking step {step}"
            )
        items = page.locator("#studyHintsHost .step-hint-item")
        hint_texts = [items.nth(i).inner_text().strip() for i in range(expected_steps)]
        return btn_labels, hint_texts

    # 1. Concrete prep pat_cloze tailored hints (no generic labels, length/initial hints shown, no answer leak)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        _seed_single_custom_lv1(
            s.page,
            {
                "id": "CUSTOM-ABSORB-HINTS",
                "s": 1,
                "n": 9611,
                "w": "absorb",
                "ipa": "",
                "pos": "動詞",
                "ph": "be absorbed in reading（読書に没頭している）",
                "m": "を吸収する；に没頭している",
                "pt": [
                    "be absorbed in A ＝ Aに没頭している",
                    "absorb A into B ＝ AをBに吸収する",
                ],
                "rel": "",
                "mk": "",
                "dt": [],
                "b": "B9601-9650",
            },
        )
        s.page.locator("#startSessionBtn").click()
        concrete = s.page.locator("[data-testid='pat-cloze-concrete']")
        concrete.wait_for(state="visible")
        assert "absorbed" in concrete.inner_text()

        prep_labels, prep_hints = _click_all_manual_hints(s.page, 4)
        for generic in ("品詞", "語源", "例文", "類義"):
            assert not any(generic in lbl for lbl in prep_labels), (
                f"Expected preposition-tailored hint labels (not generic {generic!r}), got {prep_labels}"
            )
        joined_prep = "\n".join(prep_hints)
        assert "2文字" in joined_prep, f"Expected length hint ('2文字') in concrete prep hints: {prep_hints}"
        assert "i_" in joined_prep, f"Expected initial hint ('i_') in concrete prep hints: {prep_hints}"

        standalone_in_rx = re.compile(r"(?<![A-Za-z])in(?![A-Za-z])", re.IGNORECASE)
        for idx, txt in enumerate(prep_hints, 1):
            assert not standalone_in_rx.search(txt), (
                f"Concrete prep hint {idx} leaked standalone answer 'in': {txt!r}"
            )
        s.assert_no_errors()

    # 2. Option C single primary abstract pattern fallback (only 1st pattern asked, no 'with' leak, strict 1st-pattern match)
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        _seed_single_custom_lv1(
            s.page,
            {
                "id": "CUSTOM-PROVIDE-OPTC",
                "s": 1,
                "n": 9612,
                "w": "provide",
                "ipa": "",
                "pos": "動詞",
                "ph": "",
                "m": "を供給する",
                "pt": [
                    "provide A with B ＝ AにBを供給する",
                    "provide B for A ＝ BをAに供給する",
                ],
                "rel": "",
                "mk": "",
                "dt": [],
                "b": "B9601-9650",
            },
        )
        s.page.locator("#startSessionBtn").click()
        abstract_el = s.page.locator("[data-testid='pat-cloze-abstract']")
        abstract_el.wait_for(state="visible")
        assert s.page.locator("[data-testid='pat-cloze-concrete']").count() == 0, (
            "Word without concrete phrase must use abstract fallback, not pat-cloze-concrete"
        )

        word_stage_front = s.page.locator("#studyCardArea .word-stage").inner_text()
        assert "AにBを供給する" in word_stage_front, (
            f"Expected 1st pattern Japanese 'AにBを供給する' on front prompt, got: {word_stage_front!r}"
        )
        assert "／" not in word_stage_front, (
            f"Option C abstract prompt must not join multiple patterns with '／': {word_stage_front!r}"
        )
        assert "BをAに供給する" not in word_stage_front, (
            f"Option C abstract prompt must not include 2nd pattern Japanese: {word_stage_front!r}"
        )

        _abs_labels, abs_hints = _click_all_manual_hints(s.page, 4)
        standalone_with_rx = re.compile(r"(?<![A-Za-z])with(?![A-Za-z])", re.IGNORECASE)
        for idx, txt in enumerate(abs_hints, 1):
            assert not standalone_with_rx.search(txt), (
                f"Abstract fallback hint {idx} leaked standalone preposition 'with': {txt!r}"
            )

        # Typing the 2nd pattern ('B for A') must NOT return exact
        inp = s.page.locator("[data-testid='typed-recall-input']")
        inp.fill("B for A")
        inp.press("Enter")
        fb = s.page.locator("[data-testid='typed-recall-feedback']")
        fb.wait_for(state="visible")
        assert fb.get_attribute("data-status") != "exact", (
            "Typing 2nd pattern 'B for A' must NOT match as exact when only 1st pattern was asked"
        )

        # Retry the exact same card (reload before grading preserves Lv.1 state) and type 1st pattern
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='pat-cloze-abstract']").wait_for(state="visible")
        inp2 = s.page.locator("[data-testid='typed-recall-input']")
        inp2.fill("Ｏ　ｗｉｔｈ　Ｂ")
        inp2.press("Enter")
        fb2 = s.page.locator("[data-testid='typed-recall-feedback']")
        fb2.wait_for(state="visible")
        assert fb2.get_attribute("data-status") == "exact", (
            f"Expected 1st pattern ('Ｏ　ｗｉｔｈ　Ｂ') to match as exact, got {fb2.get_attribute('data-status')!r}"
        )

        # Slash-joined prepositions in abstract pat_cloze (e.g. 'rely on/upon A') must never leak 'on' or 'upon'
        _seed_single_custom_lv1(
            s.page,
            {
                "id": "CUSTOM-RELY-SLASH",
                "s": 1,
                "n": 9613,
                "w": "rely",
                "ipa": "",
                "pos": "動詞",
                "ph": "",
                "m": "頼る",
                "pt": ["rely on/upon A ＝ Aに頼る"],
                "rel": "",
                "mk": "",
                "dt": [],
                "b": "B9601-9650",
            },
        )
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='pat-cloze-abstract']").wait_for(state="visible")
        _slash_labels, slash_hints = _click_all_manual_hints(s.page, 4)
        slash_leak_rx = re.compile(r"(?<![A-Za-z])(?:on|upon)(?![A-Za-z])", re.IGNORECASE)
        for idx, txt in enumerate(slash_hints, 1):
            assert not slash_leak_rx.search(txt), (
                f"Slash-joined abstract hint {idx} leaked 'on'/'upon': {txt!r}"
            )
        s.assert_no_errors()

    # 3. Custom AI ext_cloze hints priority, non-string sanitization, cloze headword-fallback isolation, and irregular MCQ guard
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)
        custom_pack = {
            "version": "1.1",
            "generated_at": "2026-12-05",
            "hooks": {},
            "cloze": [
                {
                    "id": "SYN-Q-CUSTOM-HINT-01",
                    "wid": "SYN-S1-05",
                    "family": "intrans_prep",
                    "stem": "The contractor had to apologize (    ) the municipal board for the late blueprint.",
                    "ja": "その請負業者は設計図の遅延について市議会に謝罪しなければならなかった。",
                    "choices": ["to", "with", "for", "at"],
                    "answer": 0,
                    "why": "apologizeは自動詞で apologize to 人 for 理由 の型をとる。",
                    "trap": "⚠️ apologize 人 は不可（to 人 が必須）",
                    "level": "common",
                    "hints": [123, {"bad": "obj"}, True, "独自ヒントA", "独自ヒントB", "独自ヒントC"],
                },
                {
                    "id": "SYN-Q-CUSTOM-HINT-02",
                    "wid": "CUSTOM-FAMILIAR-CLOZE",
                    "family": "intrans_prep",
                    "stem": "She is very familiar (    ) modern architecture.",
                    "ja": "彼女は近代建築にとても詳しい。",
                    "choices": ["with", "to", "in", "at"],
                    "answer": 0,
                    "why": "be familiar with A（Aに詳しい）の定番表現。",
                    "trap": "⚠️ familiar to は主語が物になる",
                    "level": "common",
                    "hints": ["PREP_ONLY_HINT_MUST_NOT_LEAK"],
                },
                {
                    "id": "SYN-Q-CUSTOM-HINT-03",
                    "wid": "CUSTOM-BRING-MCQ",
                    "family": "transitive_trap",
                    "stem": "The autumn storm (    ) heavy rain to the coastal towns.",
                    "ja": "秋の嵐は沿岸の町に大雨をもたらした。",
                    "choices": ["brought", "brought about", "attended", "remained"],
                    "answer": 0,
                    "why": "bring A to B の過去形 brought を選ぶ。",
                    "trap": "⚠️ bring about は別の意味",
                    "level": "common",
                },
            ],
        }
        switch_tab(s.page, "loop")
        with temp_json_file(custom_pack, "custom_hints_pack.json") as pack_path:
            upload_ai_pack(s.page, pack_path)

        s.page.evaluate(
            """() => {
                const d = new Date();
                d.setHours(0, 0, 0, 0);
                const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.cards['SYN-S1-05'] = {
                    st: 'review', step: 2, iv: 2, ef: 2.3, fsrsS: 2.2, fsrsD: 5.0,
                    reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 2 * 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='pat-cloze-concrete']").wait_for(state="visible")

        _custom_labels, custom_hints = _click_all_manual_hints(s.page, 3)
        assert "独自ヒントA" in custom_hints[0], f"Expected '独自ヒントA' in hint 1, got {custom_hints[0]!r}"
        assert "独自ヒントB" in custom_hints[1], f"Expected '独自ヒントB' in hint 2, got {custom_hints[1]!r}"
        assert "独自ヒントC" in custom_hints[2], f"Expected '独自ヒントC' in hint 3, got {custom_hints[2]!r}"
        joined_custom = "\n".join(custom_hints)
        assert "[object Object]" not in joined_custom and "123" not in joined_custom, (
            f"Non-string entries must be rejected by hint sanitization, got {custom_hints}"
        )

        # Cloze mode falling back to headword blank must NOT show prep-blank ext_cloze custom hints
        s.page.evaluate(
            """() => {
                const d = new Date();
                d.setHours(0, 0, 0, 0);
                const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [{
                    id: 'CUSTOM-FAMILIAR-CLOZE', s: 1, n: 9615, w: 'familiar',
                    ipa: '', pos: '形容詞', ph: 'be familiar with modern architecture（近代建築に詳しい）',
                    m: 'よく知っている、詳しい', pt: [],
                    rel: '', mk: '', dt: [], b: 'B9601-9650'
                }];
                st.cards['CUSTOM-FAMILIAR-CLOZE'] = {
                    st: 'review', step: 2, iv: 2, ef: 2.3, fsrsS: 2.2, fsrsD: 5.0,
                    reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 2 * 86400000, due: today, dueTs: 0, ctxIdx: 1, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyCardArea .cloze-blank").wait_for(state="visible")
        assert s.page.locator("[data-testid='pat-cloze-concrete']").count() == 0
        assert "f____" in s.page.locator("#studyCardArea .cloze-blank").inner_text()
        _cloze_labels, cloze_hints = _click_all_manual_hints(s.page, 4)
        assert "PREP_ONLY_HINT_MUST_NOT_LEAK" not in "\n".join(cloze_hints), (
            f"Headword-blank cloze fallback leaked prep-blank ext_cloze custom hints: {cloze_hints}"
        )

        # Irregular verb MCQ must not leak base headword ('bring') or inflected answer ('brought') in hints
        s.page.evaluate(
            """() => {
                const d = new Date();
                d.setHours(0, 0, 0, 0);
                const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                st.customWords = [{
                    id: 'CUSTOM-BRING-MCQ', s: 1, n: 9614, w: 'bring',
                    ipa: '', pos: '動詞', ph: 'bring heavy rain（大雨をもたらす）',
                    m: 'をもたらす', pt: ['bring A to B ＝ AをBにもたらす'],
                    rel: '', mk: '', dt: [], b: 'B9601-9650'
                }];
                st.cards['CUSTOM-BRING-MCQ'] = {
                    st: 'review', step: 3, iv: 8, ef: 2.3, fsrsS: 8.5, fsrsD: 5.0,
                    reps: 3, lapses: 0, streakFast: 0, lastGrade: 'ok',
                    lastReviewTs: Date.now() - 8 * 86400000, due: today, dueTs: 0, note: ''
                };
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#studyMcqChoicesGrid").wait_for(state="visible")
        _mcq_labels, mcq_hints = _click_all_manual_hints(s.page, 4)
        bring_leak_rx = re.compile(r"(?<![A-Za-z])(?:bring|brought)(?![A-Za-z])", re.IGNORECASE)
        for idx, txt in enumerate(mcq_hints, 1):
            assert not bring_leak_rx.search(txt), (
                f"Irregular verb MCQ hint {idx} leaked headword/answer ('bring'/'brought'): {txt!r}"
            )
        s.assert_no_errors()


def test_T1_57_learning_anomaly_monitor_hints_latency_accuracy(env: TestEnv) -> None:
    """Record hints & response times across modes, relax pat2ja threshold, and detect hint stagnation, latency shifts, accuracy drops, and confusable words."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # 1. Study card: open 2 hints, reveal, grade 'tri' -> verify attemptLog, wordMonitor, latLog record hints=2 and positive ms
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        s.page.locator("#studyHintsHost button[data-hstep='1']").click()
        s.page.locator("#studyHintsHost button[data-hstep='2']").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeTri").click()

        st1 = read_local_state(s.page)
        assert len(st1.get("attemptLog") or []) >= 1, "Expected attemptLog entry after Study grade"
        last_att = st1["attemptLog"][-1]
        assert last_att["hints"] == 2, f"Expected hints=2 in attemptLog, got {last_att}"
        assert isinstance(last_att["ms"], (int, float)) and last_att["ms"] >= 0, f"Expected measured ms, got {last_att}"
        wid1 = last_att["wid"]
        assert len((st1.get("wordMonitor") or {}).get(wid1) or []) == 1
        assert (st1.get("latLog") or {}).get(wid1, [{}])[-1].get("hints") == 2

        # 2. Pattern Quiz (型 → 日本語): verify relaxed 4.5s threshold label and pat2ja telemetry
        if s.page.locator("#pauseBtn").is_visible():
            s.page.locator("#pauseBtn").click()
        elif s.page.locator("#focusExitBtn").is_visible():
            s.page.locator("#focusExitBtn").click()
        s.page.locator("#modeBar .mode-pill[data-mode='pquiz']").click()
        s.page.locator("#pqStartBtn").wait_for(state="visible")
        s.page.locator("#pqStartBtn").click()
        s.page.locator("#pqRevealBtn").wait_for(state="visible")
        s.page.locator("#pqRevealBtn").click()
        ok_btn_txt = s.page.locator("#pqGOk").inner_text()
        assert "4.5" in ok_btn_txt, f"Expected relaxed 4.5s pat2ja threshold on #pqGOk, got {ok_btn_txt!r}"
        s.page.locator("#pqGOk").click()

        st2 = read_local_state(s.page)
        pat_att = st2["attemptLog"][-1]
        assert pat_att["fmt"] == "pat2ja", f"Expected pat2ja format in attemptLog, got {pat_att}"
        assert pat_att["src"] == "pquiz"

        # 3. Seed realistic multi-attempt anomalies:
        #    - wid_hint: hints 2 -> 2 (hint_stagnation)
        #    - wid_time: ms 1200 -> 5800 (word_time_shift)
        #    - wid_acc: ok, ok, x, x (word_acc_drop)
        #    - global accuracy drop: 8 ok followed by 6 x in attemptLog
        #    - wid_conf: confusion tag
        s.page.evaluate(
            """() => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                const wids = Object.keys(st.cards);
                const wHint = wids[0];
                const wTime = wids[1] || wids[0];
                const wAcc = wids[2] || wids[0];
                const wConf = wids[3] || wids[0];
                const now = Date.now();
                st.wordMonitor = st.wordMonitor || {};
                st.wordMonitor[wHint] = [
                    { fmt: 'en2ja', src: 'study', ms: 2400, hints: 2, ok: true, grade: 'tri', confused: false, ts: now - 60000 },
                    { fmt: 'en2ja', src: 'study', ms: 2600, hints: 2, ok: true, grade: 'tri', confused: false, ts: now - 30000 }
                ];
                st.wordMonitor[wTime] = [
                    { fmt: 'en2ja', src: 'study', ms: 1200, hints: 0, ok: true, grade: 'ok', confused: false, ts: now - 60000 },
                    { fmt: 'en2ja', src: 'study', ms: 5800, hints: 0, ok: true, grade: 'tri', confused: false, ts: now - 20000 }
                ];
                st.wordMonitor[wAcc] = [
                    { fmt: 'en2ja', src: 'study', ms: 1400, hints: 0, ok: true, grade: 'ok', confused: false, ts: now - 90000 },
                    { fmt: 'en2ja', src: 'study', ms: 1500, hints: 0, ok: true, grade: 'ok', confused: false, ts: now - 70000 },
                    { fmt: 'en2ja', src: 'study', ms: 2200, hints: 1, ok: false, grade: 'x', confused: false, ts: now - 40000 },
                    { fmt: 'en2ja', src: 'study', ms: 2500, hints: 1, ok: false, grade: 'x', confused: false, ts: now - 10000 }
                ];
                st.errTags = st.errTags || {};
                st.errTags[wConf] = ['confusion'];
                const log = [];
                for (let i = 0; i < 10; i++) {
                    log.push({ wid: wids[i % wids.length], fmt: 'en2ja', src: 'study', ms: 1500, hints: 0, ok: true, grade: 'ok', confused: false, ts: now - (20 - i) * 10000 });
                }
                for (let i = 0; i < 10; i++) {
                    log.push({ wid: wids[i % wids.length], fmt: 'pat2ja', src: 'pquiz', ms: 4200, hints: i < 4 ? 1 : 0, ok: i < 4, grade: i < 4 ? 'ok' : 'x', confused: false, ts: now - (10 - i) * 5000 });
                }
                st.attemptLog = log;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")

        # Study tab live alert strip must be visible and mention alerts
        strip = s.page.locator("[data-testid='monitor-alert-strip']")
        strip.wait_for(state="visible")
        strip_txt = strip.inner_text()
        assert "ヒント横ばい" in strip_txt and "正答率急落" in strip_txt and "混同注意" in strip_txt, (
            f"Expected monitor alert strip summary, got: {strip_txt!r}"
        )

        # Open Schedule tab -> verify full Learning Monitor dashboard
        s.page.locator("#stripOpenMonitorBtn").click()
        card = s.page.locator("[data-testid='learning-monitor-card']")
        card.wait_for(state="visible")
        assert s.page.locator("[data-alert-type='hint_stagnation']").count() >= 1
        assert s.page.locator("[data-alert-type='word_time_shift']").count() >= 1
        assert s.page.locator("[data-alert-type='word_acc_drop']").count() >= 1
        assert s.page.locator("[data-alert-type='global_acc_drop']").count() >= 1
        assert s.page.locator("[data-testid='monitor-fmt-grid'] [data-fmt='pat2ja']").count() == 1

        # Click detail modal on a flagged word -> verify per-word monitor history renders
        s.page.locator("[data-testid='monitor-alert-list'] .monitor-inspect-btn").first.click()
        s.page.locator("[data-testid='modal-word-monitor']").wait_for(state="visible")
        s.page.locator("#mClose").click()

        # Click 混同語を特訓 -> switches to Study tab and enables showConfusableChk
        s.page.locator("[data-testid='monitor-drill-confused-btn']").click()
        s.page.locator("#tab-study.active").wait_for(state="visible")
        assert s.page.locator("#showConfusableChk").is_checked()
        s.assert_no_errors()


def test_T1_58_statistical_monitor_daily_notes_and_drive_sync(env: TestEnv) -> None:
    """Verify 2-proportion z-test on review cards, daily new/review split, hint graduation rate, qualitative notes persistence, and GAS Drive sync payload."""
    with env.new_session() as s:
        boot_with_synthetic(s.page, s.base_url)

        # Mock GAS sync endpoint to capture POST body
        captured_posts = []

        def _handle_gas(route):
            req = route.request
            if req.method == "POST":
                try:
                    captured_posts.append(json.loads(req.post_data or "{}"))
                except Exception:
                    captured_posts.append({})
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "updatedAt": "2026-12-05T12:00:00Z"}))
            else:
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))

        s.page.route("https://script.google.com/macros/s/mock-monitor-sync/exec*", _handle_gas)

        # Configure sync + seed baseline review accuracy drop (15/15 -> 3/15, p < 0.05) + hint graduation
        s.page.evaluate(
            """() => {
                localStorage.setItem('systan_sync_cfg_v1', JSON.stringify({
                    enabled: true,
                    url: 'https://script.google.com/macros/s/mock-monitor-sync/exec',
                    key: 'test-key'
                }));
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                const wids = Object.keys(st.cards);
                const now = Date.now();
                const d = new Date();
                const today = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
                st.monitorDaily = {
                    '2026-11-26': {
                        appVer: 'v16', total: 10, ok: 10, hintFreeTotal: 10, hintFreeOk: 10,
                        hintGradDenom: 2, hintGradNum: 2, confused: 0,
                        byCardType: { new: { n: 0, ok: 0 }, review: { n: 10, ok: 10 } },
                        byFmt: { en2ja: { n: 10, ok: 10, hints: 0, msSamples: [1400, 1500] } }
                    },
                    '2026-11-27': {
                        appVer: 'v16', total: 5, ok: 5, hintFreeTotal: 5, hintFreeOk: 5,
                        hintGradDenom: 2, hintGradNum: 1, confused: 0,
                        byCardType: { new: { n: 0, ok: 0 }, review: { n: 5, ok: 5 } },
                        byFmt: { en2ja: { n: 5, ok: 5, hints: 0, msSamples: [1500, 1600] } }
                    },
                    '2026-11-28': {
                        appVer: 'v16', total: 5, ok: 5, hintFreeTotal: 5, hintFreeOk: 5,
                        hintGradDenom: 0, hintGradNum: 0, confused: 0,
                        byCardType: { new: { n: 0, ok: 0 }, review: { n: 5, ok: 5 } },
                        byFmt: { en2ja: { n: 5, ok: 5, hints: 0, msSamples: [1500] } }
                    },
                    [today]: {
                        appVer: 'v17', total: 15, ok: 3, hintFreeTotal: 10, hintFreeOk: 2,
                        hintGradDenom: 5, hintGradNum: 2, confused: 2,
                        byCardType: { new: { n: 0, ok: 0 }, review: { n: 15, ok: 3 } },
                        byFmt: { pat2ja: { n: 15, ok: 3, hints: 5, msSamples: [4200, 4800] } }
                    }
                };
                st.attemptLog = [
                    { wid: wids[0], fmt: 'pat2ja', src: 'pquiz', ms: 4200, hints: 1, ok: false, grade: 'x', confused: false, wasNew: false, ts: now - 5000 }
                ];
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }"""
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")

        # Open Schedule tab -> verify z-test significant drop badge & hint graduation rate & version comparison
        s.page.locator(".nav-tab[data-tab='schedule']").click()
        s.page.locator("[data-testid='learning-monitor-card']").wait_for(state="visible")
        stat_txt = s.page.locator("[data-testid='monitor-stat-summary']").inner_text()
        assert "有意低下" in stat_txt and "ヒント卒業率" in stat_txt, f"Expected z-test & grad rate, got: {stat_txt!r}"
        trend_txt = s.page.locator("[data-testid='monitor-trend-wrap']").inner_text()
        assert "v16" in trend_txt and "v17" in trend_txt, f"Expected app version comparison, got: {trend_txt!r}"

        # Record a qualitative session note
        s.page.locator("#monitorNoteTagBar [data-note-tag='📐型→日本語が重い']").click()
        s.page.locator("[data-testid='monitor-note-input']").fill("型から日本語への変換に時間がかかった")
        s.page.locator("[data-testid='monitor-note-save-btn']").click()

        notes_txt = s.page.locator("[data-testid='monitor-notes-list']").inner_text()
        assert "型→日本語が重い" in notes_txt and "型から日本語への変換に時間がかかった" in notes_txt

        # Verify automatic debounced cloud sync sends monitorHistory + monitorReportMd
        s.page.wait_for_timeout(2800)
        assert len(captured_posts) >= 1, "Expected automatic mocked GAS POST request"
        post_body = captured_posts[-1]
        assert post_body.get("monitorHistory") and post_body["monitorHistory"].get("version") == "1.0"
        assert "統計監視レポート" in (post_body.get("monitorReportMd") or "")

        # Verify persistence across reload
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator(".nav-tab[data-tab='schedule']").click()
        notes_txt2 = s.page.locator("[data-testid='monitor-notes-list']").inner_text()
        assert "型から日本語への変換に時間がかかった" in notes_txt2
        s.assert_no_errors()


def test_T1_59_new10_three_phase_micro_chunk_acquisition(env: TestEnv) -> None:
    """Option 1A: new10 3-phase micro-chunk acquisition (triage -> 3-4 word input+mini-check -> summary -> single atomic SRS graduation) + edge cases."""
    speech_stub = """(() => {
        window.__spoken = [];
        const stubSynth = {
            cancel: () => {},
            speak: (u) => { window.__spoken.push(String(u && u.text ? u.text : u || '')); },
            getVoices: () => []
        };
        try { Object.defineProperty(window, 'speechSynthesis', { value: stubSynth, configurable: true }); }
        catch (_) { window.speechSynthesis = stubSynth; }
        window.SpeechSynthesisUtterance = function(t) { this.text = t; this.lang = 'en-US'; };
    })();"""

    all_syn_wids = [w["id"] for w in load_fixture_json("synthetic_bundle.json")["words"]]

    def _seed_new_words(page, new_wids: list[str], quiz_only: bool = False) -> None:
        page.evaluate(
            """([allWids, newWids, quizOnly]) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                const targetSet = new Set(newWids);
                const keys = new Set([...Object.keys(st.cards), ...allWids]);
                for (const k of keys) {
                    if (targetSet.has(k)) {
                        st.cards[k] = {
                            st: 'new', step: 0, iv: 0, ef: 2.3, fsrsS: 0, fsrsD: 5.0,
                            reps: 0, lapses: 0, streakFast: 0, lastGrade: '',
                            due: '2099-12-31', dueTs: 0, note: ''
                        };
                    } else {
                        const prev = st.cards[k] || {};
                        st.cards[k] = Object.assign({
                            step: 1, iv: 4, ef: 2.3, fsrsS: 4.0, fsrsD: 5.0,
                            lapses: 0, streakFast: 0, lastGrade: 'ok', note: ''
                        }, prev, {
                            st: 'review',
                            reps: Math.max(1, prev.reps || 1),
                            due: '2099-12-31',
                            dueTs: 0
                        });
                    }
                }
                st.quizOnlyMode = quizOnly;
                localStorage.removeItem('systan_new10_draft_v1');
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [all_syn_wids, new_wids, quiz_only],
        )
        page.reload(wait_until="domcontentloaded")
        page.locator("#tab-study.active").wait_for(state="visible")
        page.locator("#modeBar button[data-mode='new10']").click()

    def _sum_daily_done(page) -> int:
        d = read_local_state(page).get("daily") or {}
        if "done" in d:
            return int(d["done"])
        return sum(int((v or {}).get("done", 0)) for v in d.values() if isinstance(v, dict))

    # 1. Full 10-word 3-phase flow: 3 skipped + 7 kept (4+3 chunks), Undo, hooks/fallback, audio,
    #    Phase 2B miss->retry, Pause/Reload resume, Phase 3 miss->retry, single atomic graduation.
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)
        batch10 = [f"SYN-S1-{i:02d}" for i in range(1, 11)]
        _seed_new_words(s.page, batch10, quiz_only=True)
        done_before = _sum_daily_done(s.page)

        s.page.locator("[data-testid='new10-phase-preview']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-resume-status']").count() == 0
        s.page.locator("#startSessionBtn").click()

        # Enters focus mode at Phase 1 triage
        assert s.page.evaluate("() => document.body.classList.contains('focus-study-active')")
        stepper = s.page.locator("[data-testid='new10-phase-stepper']")
        assert stepper.get_attribute("data-phase") == "triage"

        # Word 1 (SYN-S1-01 discuss): peek meaning -> keep
        s.page.locator("[data-testid='new10-triage-peek-btn']").click()
        peek_txt = s.page.locator("[data-testid='new10-triage-peek-meaning']").inner_text()
        assert "議論" in peek_txt, f"Expected meaning peek for discuss, got {peek_txt!r}"
        s.page.locator("[data-testid='new10-triage-keep']").click()

        # Word 2 (SYN-S1-02 approach): keep -> Undo via #focusUndoBtn -> skip
        s.page.locator("[data-testid='new10-triage-keep']").click()
        s.page.locator("#focusUndoBtn").click()
        assert "2/10" in s.page.locator("[data-testid='new10-phase-badge']").inner_text()
        assert "これから覚える: 1語" in s.page.locator("[data-testid='new10-triage-tally']").inner_text()
        s.page.locator("[data-testid='new10-triage-skip']").click()

        # Word 3 (SYN-S1-03 resemble): keyboard shortcut '2' to skip
        s.page.keyboard.press("2")
        # Word 4 (SYN-S1-04 survive): click skip
        s.page.locator("[data-testid='new10-triage-skip']").click()
        # Words 5..10 (SYN-S1-05..10): keep all 6 -> total 7 unknown (chunks 4 + 3), 3 skipped
        for _ in range(6):
            s.page.locator("[data-testid='new10-triage-keep']").click()

        # Verify ZERO SRS mutations occurred during Phase 1
        cards_after_p1 = read_local_state(s.page)["cards"]
        for wid in batch10:
            assert cards_after_p1[wid]["st"] == "new" and cards_after_p1[wid].get("reps", 0) == 0, (
                f"Expected zero SRS mutation before graduation for {wid}, got {cards_after_p1[wid]}"
            )

        # Phase 2A Chunk 1 (4 words: SYN-S1-01, 05, 06, 07)
        s.page.locator("[data-testid='new10-input-card']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-phase-stepper']").get_attribute("data-phase") == "chunk_input"
        badge_2a = s.page.locator("[data-testid='new10-phase-badge']").inner_text()
        assert "チャンク 1/2" in badge_2a and "1/4" in badge_2a, f"Unexpected 2A badge: {badge_2a!r}"
        assert s.page.locator("[data-testid='new10-chunk-dots'] .new10-dot").count() == 4

        # SYN-S1-01 has 3-axis hooks + phrase + audio; hooks MUST remain expanded even with quizOnlyMode=True
        input_txt = s.page.locator("[data-testid='new10-input-card']").inner_text()
        assert "議論" in input_txt and "BASE_KN_DISCUSS" in input_txt and "urban policy" in input_txt, (
            f"Expected meaning + 3-axis hooks + phrase on Phase 2A input card, got: {input_txt!r}"
        )
        assert s.page.locator("[data-testid='new10-input-card'] .hook-panel").is_visible()
        s.page.evaluate("() => { window.__spoken = []; }")
        s.page.locator("[data-testid='new10-audio-btn']").click()
        assert "discuss" in s.page.evaluate("() => window.__spoken"), "Expected audio button to speak headword"

        # Word 2 of Chunk 1 (SYN-S1-05 apologize — no hk -> fallback hook box)
        s.page.locator("[data-testid='new10-input-next']").click()
        s.page.locator("[data-testid='new10-hook-fallback']").wait_for(state="visible")
        # Advance through Words 2, 3, and 4 of Chunk 1 -> transitions to Phase 2B mini-check
        s.page.locator("[data-testid='new10-input-next']").click()
        s.page.locator("[data-testid='new10-input-next']").click()
        s.page.keyboard.press("Space")

        # Phase 2B Chunk 1 Mini-Check (4 shuffled words): miss 1st -> clear other 3 -> retry 1st -> clear
        s.page.locator("[data-testid='new10-check-card']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-phase-stepper']").get_attribute("data-phase") == "chunk_check"
        missed_hw = s.page.locator("[data-testid='new10-check-card'] .headword").inner_text().strip()
        s.page.locator("[data-testid='new10-reveal-btn']").click()
        s.page.locator("[data-testid='new10-check-answer']").wait_for(state="visible")
        s.page.locator("[data-testid='new10-check-miss']").click()

        for _ in range(3):
            s.page.locator("[data-testid='new10-reveal-btn']").click()
            s.page.locator("[data-testid='new10-check-clear']").click()

        # Missed word must return inside Chunk 1 with retry badge
        retry_badge = s.page.locator("[data-testid='new10-retry-badge']")
        retry_badge.wait_for(state="visible")
        assert "チャンク内リトライ" in retry_badge.inner_text()
        assert s.page.locator("[data-testid='new10-check-card'] .headword").inner_text().strip() == missed_hw
        s.page.locator("[data-testid='new10-reveal-btn']").click()
        s.page.locator("[data-testid='new10-check-clear']").click()

        # Transitions to Chunk 2 Input (3 words) -> verify pause & reload resume from localStorage draft!
        s.page.locator("[data-testid='new10-input-card']").wait_for(state="visible")
        assert "チャンク 2/2" in s.page.locator("[data-testid='new10-phase-badge']").inner_text()
        assert s.page.locator("[data-testid='new10-chunk-dots'] .new10-dot").count() == 3

        # Pause -> reload -> switch back to new10 -> resume status + reset button visible
        s.page.locator("#focusExitBtn").click()
        s.page.locator("[data-testid='new10-resume-status']").wait_for(state="visible")
        s.page.locator("[data-testid='new10-reset-btn']").wait_for(state="visible")
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#modeBar button[data-mode='new10']").click()
        resume_txt = s.page.locator("[data-testid='new10-resume-status']").inner_text()
        assert "チャンク 2/2" in resume_txt and "覚える 7語" in resume_txt and "既知スキップ 3語" in resume_txt, (
            f"Unexpected resume status after reload: {resume_txt!r}"
        )
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='new10-input-card']").wait_for(state="visible")

        # Complete Chunk 2 Input (3 words) + Chunk 2 Mini-Check (3 words)
        for _ in range(3):
            s.page.locator("[data-testid='new10-input-next']").click()
        s.page.locator("[data-testid='new10-check-card']").wait_for(state="visible")
        for _ in range(3):
            s.page.locator("[data-testid='new10-reveal-btn']").click()
            s.page.locator("[data-testid='new10-check-clear']").click()

        # Phase 3 Summary Test (7 words): still ZERO SRS mutations before completion!
        s.page.locator("[data-testid='new10-summary-card']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-phase-stepper']").get_attribute("data-phase") == "summary"
        cards_mid_p3 = read_local_state(s.page)["cards"]
        for wid in batch10:
            assert cards_mid_p3[wid]["st"] == "new" and cards_mid_p3[wid].get("reps", 0) == 0

        # Miss 1st summary word -> clear next 6 -> verify retry at end -> clear final word
        summary_miss_hw = s.page.locator("[data-testid='new10-summary-card'] .headword").inner_text().strip()
        s.page.locator("[data-testid='new10-reveal-btn']").click()
        s.page.locator("[data-testid='new10-summary-answer']").wait_for(state="visible")
        s.page.locator("[data-testid='new10-summary-miss']").click()
        for _ in range(6):
            s.page.locator("[data-testid='new10-reveal-btn']").click()
            s.page.locator("[data-testid='new10-summary-clear']").click()
        sum_retry = s.page.locator("[data-testid='new10-retry-badge']")
        sum_retry.wait_for(state="visible")
        assert "まとめリトライ" in sum_retry.inner_text()
        assert s.page.locator("[data-testid='new10-summary-card'] .headword").inner_text().strip() == summary_miss_hw
        s.page.locator("[data-testid='new10-reveal-btn']").click()
        s.page.locator("[data-testid='new10-summary-clear']").click()

        # Atomic graduation verification
        s.page.locator("[data-testid='new10-complete-summary']").wait_for(state="visible")
        assert not s.page.evaluate("() => document.body.classList.contains('focus-study-active')")
        assert s.page.locator("[data-testid='new10-summary-skipped-count']").inner_text().strip() == "3語"
        assert s.page.locator("[data-testid='new10-summary-learned-count']").inner_text().strip() == "7語"
        assert s.page.evaluate("() => localStorage.getItem('systan_new10_draft_v1')") is None

        cards_grad = read_local_state(s.page)["cards"]
        skipped_ids = ["SYN-S1-02", "SYN-S1-03", "SYN-S1-04"]
        learned_ids = [w for w in batch10 if w not in skipped_ids]
        for wid in skipped_ids:
            c = cards_grad[wid]
            assert c["st"] == "review" and c["reps"] == 1 and c["lapses"] == 0 and c["fsrsS"] >= 8.0, (
                f"Unexpected skipped graduation state for {wid}: {c}"
            )
        tri_count = 0
        ok_count = 0
        for wid in learned_ids:
            c = cards_grad[wid]
            assert c["reps"] == 1 and c["lapses"] == 0 and c["st"] in ("learning", "review"), (
                f"Expected clean single graduation (reps=1, lapses=0) without FSRS inflation for {wid}: {c}"
            )
            if c["lastGrade"] == "tri":
                tri_count += 1
            elif c["lastGrade"] == "ok":
                ok_count += 1
        assert tri_count >= 1 and ok_count >= 5, (
            f"Expected missed words graded tri (>=1) and clean words ok (>=5), got tri={tri_count}, ok={ok_count}"
        )
        assert _sum_daily_done(s.page) == done_before + 10, "Daily count must increment exactly once per word (10)"
        s.assert_no_errors()

    # 2. Edge cases: all skipped (0 unknown), <=4 unknown (1 chunk), 10 unknown (3+3+4) + reset, and new50 untouched
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)

        # 2a. All skipped (3 new words -> immediate graduation skipping Phase 2 & 3)
        all_skip_ids = ["SYN-S3-23", "SYN-S3-24", "SYN-S3-25"]
        _seed_new_words(s.page, all_skip_ids)
        s.page.locator("#startSessionBtn").click()
        for _ in range(3):
            s.page.locator("[data-testid='new10-triage-skip']").click()
        s.page.locator("[data-testid='new10-complete-summary']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-summary-skipped-count']").inner_text().strip() == "3語"
        assert s.page.locator("[data-testid='new10-summary-learned-count']").inner_text().strip() == "0語"
        st_skip = read_local_state(s.page)["cards"]
        for wid in all_skip_ids:
            assert st_skip[wid]["st"] == "review" and st_skip[wid]["reps"] == 1 and st_skip[wid]["lapses"] == 0

        # 2b. <=4 unknown (3 new words -> single 1/1 chunk -> summary -> graduation)
        small_ids = ["SYN-S3-26", "SYN-S3-27", "SYN-S3-28"]
        _seed_new_words(s.page, small_ids)
        s.page.locator("#startSessionBtn").click()
        for _ in range(3):
            s.page.locator("[data-testid='new10-triage-keep']").click()
        s.page.locator("[data-testid='new10-input-card']").wait_for(state="visible")
        assert "チャンク 1/1" in s.page.locator("[data-testid='new10-phase-badge']").inner_text()
        for _ in range(3):
            s.page.locator("[data-testid='new10-input-next']").click()
        for _ in range(3):
            s.page.locator("[data-testid='new10-reveal-btn']").click()
            s.page.locator("[data-testid='new10-check-clear']").click()
        s.page.locator("[data-testid='new10-summary-card']").wait_for(state="visible")
        for _ in range(3):
            s.page.locator("[data-testid='new10-reveal-btn']").click()
            s.page.locator("[data-testid='new10-summary-clear']").click()
        s.page.locator("[data-testid='new10-complete-summary']").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-summary-learned-count']").inner_text().strip() == "3語"

        # 2c. 10 unknown -> 3+3+4 chunks + draft reset (#resetNewAcqBtn)
        batch10 = [f"SYN-S1-{i:02d}" for i in range(1, 11)]
        _seed_new_words(s.page, batch10)
        s.page.locator("#startSessionBtn").click()
        for _ in range(10):
            s.page.locator("[data-testid='new10-triage-keep']").click()
        assert "チャンク 1/3" in s.page.locator("[data-testid='new10-phase-badge']").inner_text()
        assert s.page.locator("[data-testid='new10-chunk-dots'] .new10-dot").count() == 3
        draft = s.page.evaluate("() => JSON.parse(localStorage.getItem('systan_new10_draft_v1'))")
        assert [len(ch) for ch in draft["chunks"]] == [3, 3, 4], f"Expected [3,3,4] chunks, got {draft['chunks']}"

        # Pause & reset draft via #resetNewAcqBtn
        s.page.locator("#focusExitBtn").click()
        s.page.locator("[data-testid='new10-reset-btn']").click()
        assert s.page.locator("[data-testid='new10-resume-status']").count() == 0
        assert s.page.evaluate("() => localStorage.getItem('systan_new10_draft_v1')") is None

        # 2d. new50 remains untouched (standard en2jp flashcard flow, NOT new10 triage)
        s.page.locator("#modeBar button[data-mode='new50']").click()
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").wait_for(state="visible")
        assert s.page.locator("[data-testid='new10-triage-card']").count() == 0
        s.assert_no_errors()


def test_T1_60_pattern_scoped_staged_ja2en_and_receptive_protection(env: TestEnv) -> None:
    """Option 2: Pattern-scoped staged JA->EN (guided_ja2en + free_recall), zero-spoiler cues/hints, typed recall, quick scaffolds, and Receptive Protection."""
    speech_stub = """(() => {
        window.__spoken = [];
        const stubSynth = {
            cancel: () => {},
            speak: (u) => { window.__spoken.push(String(u && u.text ? u.text : u || '')); },
            getVoices: () => []
        };
        try { Object.defineProperty(window, 'speechSynthesis', { value: stubSynth, configurable: true }); }
        catch (_) { window.speechSynthesis = stubSynth; }
        window.SpeechSynthesisUtterance = function(t) { this.text = t; this.lang = 'en-US'; };
    })();"""

    def _local_today_offsets(page, offsets: list[int]) -> dict[int, str]:
        raw = page.evaluate(
            """(offs) => {
                const res = {};
                for (const off of offs) {
                    const d = new Date();
                    d.setHours(0, 0, 0, 0);
                    d.setDate(d.getDate() + off);
                    res[off] = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                }
                return res;
            }""",
            offsets,
        )
        return {int(k): v for k, v in raw.items()}

    def _seed_cards(page, card_specs: dict[str, dict], custom_words: list[dict] | None = None) -> None:
        page.evaluate(
            """([specs, customs]) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                for (const k of Object.keys(st.cards)) {
                    st.cards[k].due = '2099-12-31';
                    st.cards[k].dueTs = 0;
                }
                if (customs) st.customWords = customs;
                for (const [wid, spec] of Object.entries(specs)) {
                    st.cards[wid] = Object.assign({
                        st: 'review', step: 2, iv: 4, ef: 2.3, fsrsS: 4.0, fsrsD: 5.0,
                        reps: 2, lapses: 0, streakFast: 0, lastGrade: 'ok',
                        lastReviewTs: Date.now() - 3 * 86400000,
                        masteredFreeRecall: false, masteredReceptive: false,
                        guidedPassed: false, prodStepDown: '', lastFailType: '',
                        due: '2099-12-31', dueTs: 0, note: ''
                    }, spec);
                }
                st.adaptiveApplied = true;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            [card_specs, custom_words],
        )
        page.reload(wait_until="domcontentloaded")
        page.locator("#tab-study.active").wait_for(state="visible")

    # 1. Track B: Non-pattern words NEVER enter guided_ja2en or free_recall in auto mode + masteredReceptive
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)
        today = _local_today_offsets(s.page, [0])[0]
        _seed_cards(
            s.page,
            {
                "SYN-S4-29": {"reps": 6, "fsrsS": 30.0, "iv": 30, "due": today},
                "SYN-S5-33": {"reps": 4, "fsrsS": 16.0, "iv": 16, "due": today},
                "SYN-S5-34": {"reps": 2, "fsrsS": 3.0, "iv": 3, "due": today},
                "CUSTOM-NOPAT": {"reps": 5, "fsrsS": 24.0, "iv": 24, "due": today},
            },
            custom_words=[
                {
                    "id": "CUSTOM-NOPAT", "s": 1, "n": 9701, "w": "vivid",
                    "ipa": "", "pos": "形容詞", "ph": "", "m": "鮮やかな",
                    "rel": "", "mk": "", "dt": [], "b": "B9701-9750",
                }
            ],
        )
        bd = s.page.locator("[data-testid='adaptive-breakdown']").inner_text()
        assert "ガイド日→英" not in bd and "白紙記述" not in bd, (
            f"Non-pattern words must NEVER enter guided_ja2en/free_recall in auto mode: {bd!r}"
        )
        assert "実戦4択" in bd and "穴埋め" in bd, f"Expected receptive modes for non-pattern words: {bd!r}"

        s.page.locator("#startSessionBtn").click()
        for _ in range(4):
            assert s.page.locator("[data-testid='guided-ja2en-front']").count() == 0
            assert s.page.locator("[data-testid='free-recall-front']").count() == 0
            if s.page.locator("#studyMcqChoicesGrid").count() > 0:
                s.page.locator("#studyMcqChoicesGrid .mcq-btn").first.click()
                s.page.locator("#studyMcqFeedback").wait_for(state="visible")
                s.page.locator("#gradeOk").click()
            else:
                s.page.locator("#revealBtn").click()
                s.page.locator("#gradeOk").click()

        st_after = read_local_state(s.page)["cards"]
        assert st_after["SYN-S4-29"].get("masteredReceptive") is True, (
            f"Expected high-stability non-pattern word to set masteredReceptive=True: {st_after['SYN-S4-29']}"
        )
        s.assert_no_errors()

    # 2. Track A: guided_ja2en front cues, ZERO-SPOILER check (front + all 4 hints + audio key guard),
    #    and typed recall statuses (exact / close / word_only / partial / mismatch / empty reveal)
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)
        today = _local_today_offsets(s.page, [0])[0]

        _seed_cards(s.page, {"SYN-S1-11": {"reps": 4, "fsrsS": 15.0, "iv": 15, "due": today}})
        s.page.locator("#startSessionBtn").click()

        front = s.page.locator("[data-testid='guided-ja2en-front']")
        front.wait_for(state="visible")
        tier = s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()
        assert "応用Lv.3" in tier and "ガイド日→英" in tier, f"Unexpected tier badge: {tier!r}"
        assert s.page.locator("[data-testid='receptive-protection-badge']").is_visible()
        pat_cue = s.page.locator("[data-testid='guided-ja2en-pat-cue']").inner_text()
        assert "AにBを提供する" in pat_cue, f"Expected Japanese pattern cue, got {pat_cue!r}"
        scaf_txt = s.page.locator("[data-testid='guided-ja2en-scaffold']").inner_text()
        assert "p______" in scaf_txt and "7文字" in scaf_txt and "w___" in scaf_txt, (
            f"Expected masked initial/length/pattern scaffold, got {scaf_txt!r}"
        )

        # Zero-spoiler check on front AND audio key 'a' guard AND no input autofocus
        front_txt = front.inner_text()
        assert not re.search(r"\bprovide\b", front_txt, re.I), f"Answer leaked on guided_ja2en front: {front_txt!r}"
        assert not re.search(r"\bwith\b", front_txt, re.I), f"Preposition leaked on guided_ja2en front: {front_txt!r}"
        assert s.page.evaluate("() => document.activeElement?.id") != "studyRecallInput"
        s.page.evaluate("() => { window.__spoken = []; }")
        s.page.keyboard.press("a")
        assert s.page.evaluate("() => window.__spoken") == [], "Pressing 'a' pre-reveal in guided_ja2en must not leak audio"

        # Click all 4 manual hint steps and verify ZERO answer/preposition spoiler leak
        for step in range(1, 5):
            s.page.locator(f"#studyHintsHost button[data-hstep='{step}']").click()
        hints_txt = s.page.locator("#studyHintsHost").inner_text()
        assert not re.search(r"\bprovide\b", hints_txt, re.I), f"Headword leaked in guided_ja2en hints: {hints_txt!r}"
        assert not re.search(r"\bwith\b", hints_txt, re.I), f"Preposition leaked in guided_ja2en hints: {hints_txt!r}"

        # Typed recall statuses on guided_ja2en: exact, close, word_only, partial, empty reveal
        def _check_typed(wid: str, text: str, expected_status: str | None) -> None:
            _seed_cards(s.page, {wid: {"reps": 4, "fsrsS": 15.0, "iv": 15, "due": today}})
            s.page.locator("#startSessionBtn").click()
            inp = s.page.locator("[data-testid='typed-recall-input']")
            inp.wait_for(state="visible")
            if text:
                inp.fill(text)
                inp.press("Enter")
                fb = s.page.locator("[data-testid='typed-recall-feedback']")
                fb.wait_for(state="visible")
                assert fb.get_attribute("data-status") == expected_status, (
                    f"Input {text!r} on {wid}: expected {expected_status}, got {fb.get_attribute('data-status')}"
                )
            else:
                s.page.locator("#revealBtn").click()
                s.page.locator("#answerArea").wait_for(state="visible")
                assert s.page.locator("[data-testid='typed-recall-feedback']").count() == 0

        _check_typed("SYN-S1-11", "provide A with B", "exact")
        _check_typed("SYN-S1-11", "provid A with B", "close")
        assert "recommended" in (s.page.locator("#gradeTri").get_attribute("class") or "").split()
        _check_typed("SYN-S1-11", "provide", "word_only")
        assert "recommended" in (s.page.locator("#gradeTri").get_attribute("class") or "").split()
        _check_typed("SYN-S1-11", "provide A to B", "partial")
        assert "recommended" in (s.page.locator("#gradeTri").get_attribute("class") or "").split()
        _check_typed("SYN-S1-11", "", None)
        assert "正解の型" in s.page.locator("#answerArea").inner_text()

        # Transitive trap mismatch ('discuss about' -> mismatch + #gradeX recommended)
        _check_typed("SYN-S1-01", "discuss about", "mismatch")
        assert "recommended" in (s.page.locator("#gradeX").get_attribute("class") or "").split()

        # Non-verb pattern-bearing word ('SYN-S4-30 despite') also gets guided_ja2en & exact match
        _check_typed("SYN-S4-30", "despite A", "exact")
        s.assert_no_errors()

    # 3. Promotion guided_ja2en -> free_recall (via guidedPassed) + free_recall quick scaffold chips
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)
        today = _local_today_offsets(s.page, [0])[0]
        _seed_cards(s.page, {"SYN-S1-11": {"reps": 4, "fsrsS": 15.0, "iv": 15, "due": today}})
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='typed-recall-input']").fill("provide A with B")
        s.page.locator("[data-testid='typed-recall-input']").press("Enter")
        s.page.locator("#gradeOk").click()

        c_after_guided = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_after_guided.get("guidedPassed") is True and c_after_guided["reps"] == 5

        # Force due today (keeping s>=14, reps=5, guidedPassed=True) -> promotes to Lv.4 free_recall
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                st.cards['SYN-S1-11'].due = today;
                st.cards['SYN-S1-11'].dueTs = 0;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()

        fr_front = s.page.locator("[data-testid='free-recall-front']")
        fr_front.wait_for(state="visible")
        tier_fr = s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()
        assert "応用Lv.4" in tier_fr and "白紙記述" in tier_fr, f"Expected Lv.4 free_recall, got {tier_fr!r}"
        assert not s.page.locator("[data-testid='quick-scaffold-slot']").is_visible()
        assert not re.search(r"\bprovide\b|\bwith\b", fr_front.inner_text(), re.I)

        # Quick scaffold buttons reveal masked initial/length & pattern skeleton without leaking full answer
        s.page.locator("[data-testid='quick-scaffold-initial']").click()
        slot = s.page.locator("[data-testid='quick-scaffold-slot']")
        slot.wait_for(state="visible")
        assert "p______" in slot.inner_text() and "7文字" in slot.inner_text()
        assert s.page.locator("[data-testid='quick-scaffold-initial']").is_disabled()
        s.page.locator("[data-testid='quick-scaffold-pattern']").click()
        assert "w___" in slot.inner_text()
        assert not re.search(r"\bprovide\b|\bwith\b", slot.inner_text(), re.I)
        s.assert_no_errors()

    # 4. Receptive Protection on free_recall & guided_ja2en fail (x), Undo, sameSessionRepeat integrity,
    #    gentle step-down on reload, Leech protection, and normal receptive fail contrast.
    with env.new_session(init_script=speech_stub) as s:
        boot_with_synthetic(s.page, s.base_url)
        dates = _local_today_offsets(s.page, [0, 1])
        today, tomorrow = dates[0], dates[1]

        _seed_cards(
            s.page,
            {
                "SYN-S1-11": {
                    "reps": 5, "fsrsS": 24.0, "recS": 24.0, "iv": 24,
                    "lapses": 4, "guidedPassed": True, "due": today,
                }
            },
        )
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='free-recall-front']").wait_for(state="visible")
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeX").click()

        # Verify Receptive Protection after free_recall 'x'
        c_prot1 = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_prot1["fsrsS"] >= 24.0 * 0.85 - 0.01, f"Expected protected fsrsS >= 20.4, got {c_prot1['fsrsS']}"
        assert c_prot1["recS"] == 24.0
        assert c_prot1["st"] == "review", f"Must NOT drop to relearning on productive miss: {c_prot1}"
        assert c_prot1["lapses"] == 4 and not c_prot1.get("leechSuspended"), (
            f"Productive miss must NOT increment receptive lapses or trigger Leech suspend: {c_prot1}"
        )
        assert c_prot1.get("prodLapses") == 1
        assert c_prot1.get("lastFailType") == "productive"
        assert c_prot1.get("prodStepDown") == "guided_ja2en"
        assert c_prot1["due"] == tomorrow

        # Spliced in-session retry must be guided_ja2en (再挑戦)
        s.page.locator("[data-testid='guided-ja2en-front']").wait_for(state="visible")
        assert "ガイド日→英" in s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()

        # Undo restores exact pre-fail card and returns to free_recall
        s.page.locator("#focusUndoBtn").click()
        s.page.locator("[data-testid='free-recall-front']").wait_for(state="visible")
        c_undone = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_undone["fsrsS"] == 24.0 and c_undone.get("prodStepDown", "") == "" and c_undone["due"] == today

        # Re-fail free_recall -> pass in-session sameSessionRepeat guided_ja2en retry -> verify NO inflation / step-down kept!
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeX").click()
        s_after_x1 = read_local_state(s.page)["cards"]["SYN-S1-11"]["fsrsS"]
        s.page.locator("[data-testid='guided-ja2en-front']").wait_for(state="visible")
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        c_after_retry1 = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_after_retry1["fsrsS"] <= s_after_x1 + 0.01, (
            f"sameSessionRepeat retry must NOT inflate fsrsS after productive miss: before={s_after_x1}, after={c_after_retry1['fsrsS']}"
        )
        assert c_after_retry1["due"] == tomorrow, f"Expected due to remain tomorrow after in-session retry, got {c_after_retry1['due']}"
        assert c_after_retry1.get("prodStepDown") == "guided_ja2en", (
            f"Expected prodStepDown='guided_ja2en' preserved for tomorrow's review: {c_after_retry1}"
        )

        # Simulate next day (due=today): honors prodStepDown='guided_ja2en' (NOT dropped to en2jp)
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                st.cards['SYN-S1-11'].due = today;
                st.cards['SYN-S1-11'].dueTs = 0;
                st.cards['SYN-S1-11'].lastReviewTs = Date.now() - 86400000;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        s.page.locator("[data-testid='guided-ja2en-front']").wait_for(state="visible")
        assert "ガイド日→英（再定着）" in s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()

        # Fail guided_ja2en -> receptive floor protects fsrsS >= recFloor*0.75 (18.0), steps down to pat_cloze
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeX").click()
        c_prot2 = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_prot2["fsrsS"] >= 24.0 * 0.75 - 0.01, f"Expected recS floor protection >= 18.0, got {c_prot2['fsrsS']}"
        assert c_prot2["st"] == "review" and c_prot2["lapses"] == 4 and not c_prot2.get("leechSuspended")
        assert c_prot2.get("prodStepDown") == "pat_cloze" and c_prot2["due"] == tomorrow
        assert "型穴埋め" in s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()

        # Pass in-session pat_cloze retry -> still preserves tomorrow step-down
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        c_after_retry2 = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_after_retry2.get("prodStepDown") == "pat_cloze" and c_after_retry2["due"] == tomorrow

        # Next day: pat_cloze (再定着) -> pass clears prodStepDown
        s.page.evaluate(
            """(today) => {
                const st = JSON.parse(localStorage.getItem('systan_srs_state_v2'));
                st.cards['SYN-S1-11'].due = today;
                st.cards['SYN-S1-11'].dueTs = 0;
                st.cards['SYN-S1-11'].lastReviewTs = Date.now() - 86400000;
                localStorage.setItem('systan_srs_state_v2', JSON.stringify(st));
            }""",
            today,
        )
        s.page.reload(wait_until="domcontentloaded")
        s.page.locator("#tab-study.active").wait_for(state="visible")
        s.page.locator("#startSessionBtn").click()
        assert "型穴埋め（再定着）" in s.page.locator("[data-testid='adaptive-tier-badge']").inner_text()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeOk").click()
        c_cleared = read_local_state(s.page)["cards"]["SYN-S1-11"]
        assert c_cleared.get("prodStepDown") == "" and c_cleared.get("lastFailType") == ""

        # Contrast: normal receptive fail on en2jp DOES reset to relearning & increment lapses
        _seed_cards(s.page, {"SYN-S1-05": {"reps": 1, "fsrsS": 8.0, "recS": 8.0, "iv": 8, "lapses": 0, "due": today}})
        s.page.locator("#startSessionBtn").click()
        s.page.locator("#revealBtn").click()
        s.page.locator("#gradeX").click()
        c_rec_fail = read_local_state(s.page)["cards"]["SYN-S1-05"]
        assert c_rec_fail["st"] == "relearning" and c_rec_fail["lapses"] == 1
        assert c_rec_fail.get("lastFailType") == "receptive" and c_rec_fail["fsrsS"] < 4.0
        s.assert_no_errors()





