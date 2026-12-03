"""Optional browser smoke test for the main dashboard flow.

Run manually against a local server:

    RUN_BROWSER_SMOKE=1 F1_ANALYZER_BASE_URL=http://127.0.0.1:8000 python3 -m pytest tests/test_browser_smoke.py

The test is skipped during normal unit-test runs because it needs Playwright,
a running Dash app, and live OpenF1 historical data availability.
"""
import os
from urllib.parse import urlencode

import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_BROWSER_SMOKE") != "1",
    reason="Browser smoke test is opt-in; set RUN_BROWSER_SMOKE=1.",
)


@pytest.mark.parametrize(
    ("viewport", "mobile"),
    [
        ({"width": 1440, "height": 1000}, False),
        ({"width": 390, "height": 844}, True),
    ],
    ids=("desktop", "mobile"),
)
def test_url_restore_numbered_laps_replay_and_views(viewport, mobile):
    sync_api = pytest.importorskip("playwright.sync_api")

    base_url = os.getenv("F1_ANALYZER_BASE_URL", "http://127.0.0.1:8000")
    with sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport=viewport, is_mobile=mobile, has_touch=mobile)
        try:
            query = urlencode({
                "year": 2023,
                "race": "Monaco Grand Prix",
                "session": "Race",
                "driver1": "VER",
                "driver2": "ALO",
                "tab": "tab-telemetry",
            })
            page.goto(f"{base_url.rstrip('/')}?{query}", wait_until="domcontentloaded")
            dismiss_phone_notice = page.locator("#phone-disclaimer-dismiss-btn")
            if mobile:
                dismiss_phone_notice.wait_for(state="visible", timeout=20_000)
                dismiss_phone_notice.click()
            speed_plot = page.locator("#speed-graph .js-plotly-plot")
            speed_plot.wait_for(timeout=180_000)
            page.wait_for_function(
                "() => (document.querySelector('#speed-graph .js-plotly-plot')?.data?.length || 0) > 0",
                timeout=180_000,
            )

            # Selection is serialized so a copied/reloaded analysis keeps the
            # chosen session, drivers, view and numbered laps.
            page.wait_for_function(
                "() => new URL(window.location.href).searchParams.has('year') && "
                "new URL(window.location.href).searchParams.has('session')",
                timeout=30_000,
            )
            saved_url = page.url
            page.goto(saved_url, wait_until="domcontentloaded")
            if mobile and dismiss_phone_notice.is_visible():
                dismiss_phone_notice.click()
            speed_plot.wait_for(timeout=180_000)
            page.wait_for_function(
                "() => (document.querySelector('#speed-graph .js-plotly-plot')?.data?.length || 0) > 0",
                timeout=180_000,
            )

            if not mobile:
                page.locator("#d1-lap-dropdown").click()
                page.get_by_role("option", name="Lap 2", exact=True).click()
                page.locator("#d2-lap-dropdown").click()
                page.get_by_role("option", name="Lap 2", exact=True).click()

                speed_plot.scroll_into_view_if_needed()
                hover_target_script = """(graph, fraction) => {
                    const traces = (graph._fullData || []).filter(trace =>
                        / (ahead|behind)$/.test(trace.name || '')
                    );
                    const xaxis = graph._fullLayout.xaxis;
                    const yaxis = graph._fullLayout.yaxis;
                    const targetDistance = (xaxis.range[1] - xaxis.range[0]) * fraction;
                    let point = null;
                    for (const trace of traces) {
                        let index = -1;
                        let bestDistance = Infinity;
                        for (let i = 0; i < trace.x.length; i++) {
                            if (!Number.isFinite(trace.x[i]) || !Number.isFinite(trace.y[i])) continue;
                            const distance = Math.abs(trace.x[i] - targetDistance);
                            if (distance < bestDistance) {
                                bestDistance = distance;
                                index = i;
                            }
                        }
                        if (index >= 0) {
                            point = {x: trace.x[index], y: trace.y[index]};
                            break;
                        }
                    }
                    if (!point) return null;
                    const bounds = graph.getBoundingClientRect();
                    return {
                        x: bounds.left + xaxis._offset + xaxis.l2p(point.x),
                        y: bounds.top + yaxis._offset + yaxis.l2p(point.y),
                    };
                }"""
                hover_target = speed_plot.evaluate(hover_target_script, 0.7)
                if hover_target:
                    page.mouse.move(hover_target["x"], hover_target["y"])
                    page.wait_for_function("""() => {
                        const map = document.querySelector('#mini-track-map .js-plotly-plot');
                        const canvas = map?.querySelector('.f1-replay-map-canvas');
                        const svg = map?.querySelector('.svg-container');
                        return canvas?.isConnected && svg?.style.visibility === 'hidden';
                    }""", timeout=10_000)
                    first_hover_image = page.locator(
                        "#mini-track-map .f1-replay-map-canvas"
                    ).evaluate("canvas => canvas.toDataURL()")
                    second_hover_target = speed_plot.evaluate(hover_target_script, 0.35)
                    page.mouse.move(second_hover_target["x"], second_hover_target["y"])
                    page.wait_for_function("""before => {
                        const canvas = document.querySelector('#mini-track-map .f1-replay-map-canvas');
                        return canvas && canvas.toDataURL() !== before;
                    }""", arg=first_hover_image, timeout=10_000)
                    page.wait_for_function(
                        "() => getComputedStyle(document.querySelector('#live-telemetry-dashboard')).display === 'none'",
                        timeout=5_000,
                    )

            for control in ("#play-lap-btn", "#pause-resume-lap-btn", "#exit-lap-replay-btn"):
                page.locator(control).wait_for(state="visible", timeout=30_000)
            play = page.locator("#play-lap-btn")
            if play.is_enabled():
                play.click()
                page.wait_for_function(
                    "() => { const layout = document.querySelector('#speed-graph .js-plotly-plot')?.layout; const cursor = layout?.shapes?.find(shape => shape.name === 'playback-cursor'); return layout?.xaxis4?.title?.text === 'Elapsed lap time (s)' && layout?.xaxis?.ticksuffix === 'm' && layout?.shapes?.filter(shape => shape.name === 'playback-cursor').length === 1 && cursor?.xref === 'x2' && cursor?.y0 === 0 && cursor?.y1 === 0.81; }",
                    timeout=10_000,
                )
                page.locator("#pause-resume-lap-btn").click()
                page.locator("#exit-lap-replay-btn").click()
                page.wait_for_function(
                    "() => document.querySelector('#speed-graph .js-plotly-plot')?.layout?.xaxis4?.title?.text === 'Derived distance (m)'",
                    timeout=10_000,
                )

            page.locator("#download-active-chart-btn").wait_for(state="visible")
            page.locator("#download-active-chart-btn").click()
            page.wait_for_function(
                "() => document.querySelector('#export-status')?.textContent.includes('Chart download started')",
                timeout=30_000,
            )

            page.locator("#main-tabs").click()
            page.get_by_role("option", name="Track map", exact=True).click()
            page.locator("#trackmap-lap-summary", has_text="Lap").wait_for(timeout=30_000)
            map_plot = page.locator('[id="2d-dominance-graph"] .js-plotly-plot')
            map_plot.wait_for(timeout=180_000)

            if not mobile:
                page.get_by_label("Braking").check()
                map_plot.wait_for(timeout=180_000)
                page.get_by_label("Speed").check()
                map_plot.wait_for(timeout=180_000)

            page.locator("#main-tabs").click()
            page.get_by_role("option", name="Race & pace", exact=True).click()
            page.locator("#race-gaps-graph .js-plotly-plot").wait_for(timeout=180_000)
            page.wait_for_function(
                "() => (document.querySelector('#race-gaps-graph .js-plotly-plot')?.data?.length || 0) > 0",
                timeout=180_000,
            )
        finally:
            browser.close()
