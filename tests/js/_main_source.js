/*
 * Text of server/main.py together with the modules split out of it.
 *
 * Mirrors main_family_source() in tests/python/_paths.py: MAIN_PARTS must list the same files in
 * the same order. A file that does not exist yet is skipped, so with only main.py present the
 * result is exactly the text of main.py.
 *
 * Not a test itself: without the `test_` prefix the CI loop skips it.
 */
const fs = require('fs');
const path = require('path');

const SERVER = path.join(__dirname, '..', '..', 'server');

// Paths relative to server/. A split adds its new file here and in _paths.py.
const MAIN_PARTS = [
  'main.py',
  'routes/model_signin.py',
  'routes/connect.py',
  'routes/settings_page.py',
  'routes/backup.py',
  'routes/provider_models.py',
  'routes/memory_page.py',
  'routes/brains.py',
  'routes/studio.py',
  'routes/notes_share.py',
  'routes/usage.py',
  'usage_glue.py',
  'workflow_runner.py',
  'routes/autostart.py',
  'routes/changelog.py',
  'routes/terminal_socket.py',
  'routes/chat_sessions.py',
  'routes/projects.py',
  'routes/runtime_page.py',
  'routes/owner_chat_channels.py',
  'routes/bot_webhooks.py',
  'team_host.py',
  'team_engines.py',
  'app_guards.py',
  'memory_layout.py',
  'prompt_assembly.py',
  'routes/owner_auth.py',
  'routes/account_security.py',
  'account_wiring.py',
  'provider_cards.py',
  'resonance_glue.py',
  'chat_routing.py',
  'engine_streams.py',
  'write_path.py',
  'reasoning_levels.py',
  'routes/provider_settings.py',
  'brain_paths.py',
  'routes/file_manager.py',
  'improvement_loops.py',
  'scheduler_glue.py',
  'chat_background.py',
  'brain_index_wiring.py',
  'routes/media_plugins.py',
  'routes/app_update.py',
  'routes/voice.py',
  'chat_turn.py',
  'routes/web_chat.py',
  'chat_socket.py',
  'model_gates.py',
  'routes/home_ollama.py',
  'telegram_core.py',
  'bot_turn_parts.py',
  'bot_tool_turns.py',
  'telegram_menus.py',
  'github_app.py',
  'routes/cli_channel.py',
  'web_chat_commands.py',
  'routes/team_share.py',
  'pulse_glue.py',
  'learned_tab.py',
  'improvement_wiring.py',
  'routes/office_page.py',
];

function mainFamilySource() {
  return MAIN_PARTS.map((part) => path.join(SERVER, part))
    .filter((file) => fs.existsSync(file))
    .map((file) => fs.readFileSync(file, 'utf8'))
    .join('\n');
}

module.exports = { MAIN_PARTS, mainFamilySource };
