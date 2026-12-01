"""AI analysis callbacks: session context building, question answering, history navigation."""
import dash
import logging
from dash import ClientsideFunction
from dash.dependencies import Input, Output, State
from dash.exceptions import PreventUpdate
import flask

from ai_config import AI_ENABLED, GEMINI_API_KEY, GEMINI_MODELS
from ai_cache import USER_DAILY_LIMIT
from callbacks_shared import _has_valid_lap, _lap_dropdown_to_mode, _pick_driver_lap, _timed_callback, _trim_history


def _ai_lap_label(value):
    if value in (None, '', 'fastest'):
        return 'fastest'
    return f"Lap {int(value)}"


def _ai_context_header(params, d1_lap_value='fastest', d2_lap_value='fastest'):
    """Return the stable header used to identify loaded AI context."""
    if not params:
        return ""
    return (
        f"{params.get('year')} {params.get('race')} | {params.get('session_type')} | "
        f"{params.get('driver1')} vs {params.get('driver2')} | "
        f"laps {params.get('driver1')}={_ai_lap_label(d1_lap_value)}, "
        f"{params.get('driver2')}={_ai_lap_label(d2_lap_value)}"
    )


def _ai_context_matches_params(session_context, params, d1_lap_value='fastest', d2_lap_value='fastest'):
    """Return True when the browser-stored context belongs to current dashboard params."""
    header = _ai_context_header(params, d1_lap_value, d2_lap_value)
    return bool(header and isinstance(session_context, str) and session_context.startswith(f"{header}\n\n"))


def _build_ai_session_context(params, d1_lap_value='fastest', d2_lap_value='fastest'):
    """Build the AI context for the current dashboard params."""
    if not params or not all(params.get(key) for key in ('year', 'race', 'session_type', 'driver1', 'driver2')):
        return ""

    import pandas as pd
    from data import load_session_with_preload
    from data import get_best_lap
    from ai_utils import _gather_session_context

    year, race, session_type = params['year'], params['race'], params['session_type']
    driver1, driver2 = params['driver1'], params['driver2']
    # The session summary is useful even when selected-lap telemetry is absent.
    # Keep the optional trace request separate so a sparse telemetry response
    # cannot erase classification, strategy, weather, or race-control context.
    session = load_session_with_preload(
        year, race, session_type, laps=True, weather=True, messages=True,
        results=True, strategy=True, race_context=True, circuit=True,
    )
    d1_mode, d1_lap_num = _lap_dropdown_to_mode(d1_lap_value)
    d2_mode, d2_lap_num = _lap_dropdown_to_mode(d2_lap_value)
    lap1 = _pick_driver_lap(session, driver1, d1_mode, d1_lap_num, get_best_lap)
    lap2 = _pick_driver_lap(session, driver2, d2_mode, d2_lap_num, get_best_lap)
    lap1_valid = _has_valid_lap(lap1, pd)
    lap2_valid = _has_valid_lap(lap2, pd)
    tel1 = tel2 = None
    telemetry_note = ''
    if lap1_valid and lap2_valid:
        try:
            from telemetry_prep import prepare_selected_lap_comparison
            comparison = prepare_selected_lap_comparison(
                {"year": year, "race": race, "session_type": session_type, "driver1": driver1, "driver2": driver2},
                d1_mode, d2_mode, d1_lap_num, d2_lap_num,
            )
            lap1, lap2 = comparison["lap1"], comparison["lap2"]
            tel1, tel2 = comparison["tel1"], comparison["tel2"]
            fallback_notes = []
            if "telemetry L" in comparison.get("lbl1", ""):
                fallback_notes.append(f"{driver1} fastest lap had no usable trace; a valid lap {lap1.get('lap_number')} trace was substituted.")
            if "telemetry L" in comparison.get("lbl2", ""):
                fallback_notes.append(f"{driver2} fastest lap had no usable trace; a valid lap {lap2.get('lap_number')} trace was substituted.")
            telemetry_note = " ".join(fallback_notes)
        except Exception as telemetry_error:
            # Preserve the full session summary and never ask the model to infer
            # trace-derived claims when selected-lap data is unavailable.
            logging.warning('AI context telemetry unavailable: %s', type(telemetry_error).__name__)
            tel1 = tel2 = None
            telemetry_note = (
                'No usable OpenF1 selected-lap telemetry trace was available. '
                'Do not infer speed, braking, throttle, gear, GPS, or lap-delta details.'
            )
    else:
        telemetry_note = (
            'No valid timed lap is available for one or both selected drivers. '
            'Session classification, strategy, weather, and race-control context may still be used; '
            'do not infer lap-time or telemetry comparisons.'
        )
    context = _gather_session_context(
        session,
        session_type,
        driver1,
        driver2,
        selected_lap_context={
            'lap1': lap1,
            'lap2': lap2,
            'tel1': tel1,
            'tel2': tel2,
            'label': f"{driver1} {_ai_lap_label(d1_lap_value)} vs {driver2} {_ai_lap_label(d2_lap_value)}",
        }
    )
    if telemetry_note:
        context = f'{context}\n\n=== TELEMETRY AVAILABILITY ===\n{telemetry_note}'
    return f"{_ai_context_header(params, d1_lap_value, d2_lap_value)}\n\n{context}"


def register_ai_callbacks(app):
    """Register AI analysis callbacks."""

    @app.callback(
        [Output('ai-analysis-panel', 'style'), Output('ai-panel-open-store', 'data')],
        [Input('ai-open-button', 'n_clicks'), Input('ai-close-button', 'n_clicks')],
        [State('ai-panel-open-store', 'data')],
        prevent_initial_call=True,
    )
    def toggle_ai_panel(_open_clicks, _close_clicks, is_open):
        trigger = dash.callback_context.triggered_id
        is_open = trigger == 'ai-open-button' if trigger in {'ai-open-button', 'ai-close-button'} else bool(is_open)
        return ({'display': 'flex'} if is_open else {'display': 'none'}), is_open

    @app.callback(
        [Output('ai-ask-button', 'disabled'),
         Output('ai-question-input', 'placeholder')],
        [Input('session-context-store', 'data'), Input('ai-panel-open-store', 'data'),
         Input('dashboard-params-store', 'data'),
         Input('d1-lap-dropdown', 'value'), Input('d2-lap-dropdown', 'value')]
    )
    def update_ai_input_state(session_context, panel_open, params, d1_lap_value, d2_lap_value):
        if not AI_ENABLED:
            return True, "AI Analysis is not configured."
        if not params:
            return True, "Update the dashboard before asking AI about a session."
        if panel_open and not _ai_context_matches_params(session_context, params, d1_lap_value, d2_lap_value):
            return False, "Ask about this session... context will finish loading if needed."
        return False, 'Ask about this session... (e.g. "What was the optimal strategy in this race?")'

    @app.callback(
        Output('session-context-store', 'data', allow_duplicate=True),
        [Input('dashboard-params-store', 'data'), Input('ai-panel-open-store', 'data'),
         Input('d1-lap-dropdown', 'value'), Input('d2-lap-dropdown', 'value'),
         Input('preload-status-interval', 'n_intervals'), Input('active-tab-preload-store', 'data')],
        [State('session-context-store', 'data')],
        prevent_initial_call=True
    )
    def update_ai_session_context(params, panel_open, d1_lap_value, d2_lap_value, _n, _preload_state, current_context):
        if not params or not panel_open:
            return dash.no_update

        from data import background_preload_enabled, ensure_preload_for_tab
        status = ensure_preload_for_tab(params, 'tab-racepace')
        if background_preload_enabled() and status.get('status') != 'ready':
            return dash.no_update

        if _ai_context_matches_params(current_context, params, d1_lap_value, d2_lap_value):
            return dash.no_update

        year, race, session_type = params['year'], params['race'], params['session_type']
        with _timed_callback('update_ai_session_context', year=year, race=race, session=session_type):
            try:
                return _build_ai_session_context(params, d1_lap_value, d2_lap_value)
            except Exception as e:
                logging.error(f"AI Context Error: {e}")
                return ""

    # AI history navigation (clientside).
    app.clientside_callback(
        ClientsideFunction(namespace='clientside', function_name='updateAIHistoryIndex'),
        Output('ai-history-index-store', 'data', allow_duplicate=True),
        [Input('ai-prev-btn', 'n_clicks'), Input('ai-next-btn', 'n_clicks')],
        [State('ai-history-store', 'data'), State('ai-history-index-store', 'data')],
        prevent_initial_call=True
    )

    app.clientside_callback(
        ClientsideFunction(namespace='clientside', function_name='renderAIState'),
        [Output('ai-question-display', 'children'),
         Output('ai-answer-display', 'children'),
         Output('ai-question-container', 'style'),
         Output('ai-prev-btn', 'disabled'), Output('ai-next-btn', 'disabled'),
         Output('ai-history-position', 'children'), Output('ai-history-nav', 'style')],
        [Input('ai-history-store', 'data'), Input('ai-history-index-store', 'data')]
    )

    @app.callback(
        [Output('ai-history-store', 'data', allow_duplicate=True),
         Output('ai-history-index-store', 'data', allow_duplicate=True)],
        [Input('dashboard-params-store', 'data'),
         Input('d1-lap-dropdown', 'value'), Input('d2-lap-dropdown', 'value')],
        prevent_initial_call=True
    )
    def reset_ai_history_on_session_change(_params, _d1_lap_value, _d2_lap_value):
        return [], 0

    @app.callback(
        [Output('ai-history-store', 'data'), Output('ai-question-input', 'value'),
         Output('ai-history-index-store', 'data'), Output('ai-loading-dummy', 'children')],
        [Input('ai-ask-button', 'n_clicks'), Input('ai-question-input', 'n_submit')],
        [State('ai-question-input', 'value'), State('session-context-store', 'data'),
         State('ai-history-store', 'data'), State('dashboard-params-store', 'data'),
         State('d1-lap-dropdown', 'value'), State('d2-lap-dropdown', 'value')],
        prevent_initial_call=True
    )
    def ask_ai(n_clicks, n_submit, question, session_context, history, params, d1_lap_value, d2_lap_value):
        """Send user question + session context to Gemini with guardrails."""
        if history is None:
            history = []
        history = _trim_history(history)

        total_clicks = (n_clicks or 0) + (n_submit or 0)
        if total_clicks == 0 or not question or not question.strip():
            raise PreventUpdate

        # Guard: API key.
        if not GEMINI_API_KEY:
            err = "AI Analysis is not available at this time."
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''

        # Guard: session context.
        if not _ai_context_matches_params(session_context, params, d1_lap_value, d2_lap_value):
            session_context = ""

        if not session_context and params:
            try:
                with _timed_callback(
                    'ask_ai_context_recovery',
                    year=params.get('year'),
                    race=params.get('race'),
                    session=params.get('session_type')
                ):
                    session_context = _build_ai_session_context(params, d1_lap_value, d2_lap_value)
            except Exception as e:
                logging.error(f"AI Context Recovery Error: {e}")
                session_context = ""

        if not session_context:
            if params:
                err = "⚠️ AI session context could not be loaded for the selected dashboard session. Try Update Dashboard again, then ask your question."
            else:
                err = "⚠️ No session data loaded. Select a session and drivers, then click Update Dashboard."
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''

        # Guard: input length.
        question = question.strip()
        if len(question) < 10:
            err = "⚠️ Please ask a more specific question (at least 10 characters)."
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''
        if len(question) > 300:
            err = "⚠️ Question is too long. Please keep it under 300 characters."
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''

        # Guard: per-user rate limit.
        forwarded_for = flask.request.headers.get('X-Forwarded-For', '')
        raw_ip = forwarded_for.split(',')[0].strip() if forwarded_for else flask.request.remote_addr

        from ai_cache import check_user_limit, get_cached_response, store_cached_response
        from ai_utils import build_ai_prompt

        allowed, current_count = check_user_limit(raw_ip)
        if not allowed:
            err = f"🛑 **Daily Limit Reached.** You have used your {USER_DAILY_LIMIT} AI analysis requests for today. Please come back tomorrow for more requests!"
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''

        with _timed_callback('ask_ai', question_len=len(question)):
            # Check response cache first.
            cached = get_cached_response(session_context, question)
            if cached:
                new_history = _trim_history(history + [{'question': question, 'answer': cached}])
                return new_history, '', len(new_history) - 1, ''


            last_error = ""
            for model_name in GEMINI_MODELS:
                try:
                    from google import genai
                    client = genai.Client(api_key=GEMINI_API_KEY)
                    prompt = build_ai_prompt(session_context, question, history)

                    response = client.models.generate_content(model=model_name, contents=prompt)
                    answer = response.text

                    # Append model attribution.
                    attribution = f"\n\n---\n*Response generated by {model_name}*"
                    full_answer = answer + attribution

                    # Cache response for identical future question/context.
                    store_cached_response(session_context, question, full_answer)

                    new_history = _trim_history(history + [{'question': question, 'answer': full_answer}])
                    return new_history, '', len(new_history) - 1, ''

                except Exception as e:
                    last_error = type(e).__name__
                    logging.warning(f"AI model failed; trying fallback model={model_name} error_type={last_error}")
                    # Try next model on failure.
                    continue

            # All models failed.
            err = "❌ **AI Analysis is temporarily unavailable.** Please try again in a moment."
            new_history = _trim_history(history + [{'question': question, 'answer': err}])
            return new_history, '', len(new_history) - 1, ''
