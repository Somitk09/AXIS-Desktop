# AXIS desktop app

    pip install -r requirements.txt
    python3 axis_gui.py            # or: python3 -m gui

Launching it again while it is running just summons the existing window.

## Two modes, one window
- **Compact bar**: just the command box; the latest answer appears beneath it. Summon it anywhere.
- **Full window**: a left rail (Home, Tasks, Projects, Lab, System) and one focused view at a time.
Toggle with the chevron button, `Ctrl+D`, or double-click the title bar. `F11` = real fullscreen.

## Keys
`Ctrl+1..5` switch views  ·  `Ctrl+K` focus the command box  ·  `Tab` complete a command  ·  `↑/↓` history
`Esc` clears text > clears the answer > back to Home > compact bar > hides to the tray  ·  `Ctrl+Q` quit

## Always-on
Closing hides to the tray; AXIS keeps running. Hidden = every animation timer stopped.
Optional global hotkey: `pip install pynput`, then Ctrl+Alt+Space (change with `AXIS_HOTKEY`, e.g. `"<alt>+<space>"`).
macOS asks for Accessibility permission the first time. Tray menu: always-on-top, hide-when-unfocused, opacity.

## Things to try
- Tasks: tick a checkbox, add one in the field (`call supplier due friday !high`), or say "remind me to order servos".
- `graph sin(x), x^2/4 from -6 to 6` draws live in Lab (hover for f(x), f'(x) and the tangent).
- Projects: drag a file disc into the bin; it moves to `<projects>/.trash/` (never deleted); press Undo.
- Drop a file from Finder onto the window: it is copied into the active project.
- Say things naturally. When AXIS asks "did you mean...?", click Yes/No; it learns from your answers.
