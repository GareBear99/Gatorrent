# Desktop Shortcut Feature

## Overview
Gatorrent now automatically prompts users to create a desktop shortcut on first run through the splash screen.

## How It Works

### First Run Experience
1. User launches Gatorrent for the first time
2. Splash screen appears and checks dependencies
3. After dependencies are ready, user is prompted: **"Would you like to create a desktop shortcut?"**
4. User has three choices:
   - **Yes**: Desktop shortcut is created automatically with confirmation
   - **No**: No shortcut is created, prompt may appear again next time
   - **Check "Do not ask again"**: Prompt will never appear again (regardless of Yes/No choice)

### Subsequent Runs
- The prompt will appear **every time** until user checks "Do not ask again"
- Once "Do not ask again" is checked, the prompt is permanently disabled
- A flag file is created at `~/.gatorrent/.desktop_shortcut_dont_ask` only when checkbox is checked
- This gives users multiple chances to create a shortcut without being permanently dismissed

## Implementation Details

### Files Modified
- **startup_splash.py**:
  - Added `should_prompt_desktop_shortcut()` - Checks if this is first run
  - Added `prompt_desktop_shortcut()` - Shows the prompt dialog
  - Added `create_desktop_shortcut()` - Creates the actual shortcut
  - Modified `dependencies_complete()` - Triggers shortcut prompt before launch

### Platform Support
- Currently **macOS only** (checks `platform.system() == 'Darwin'`)
- Uses AppleScript/osascript to create Finder aliases
- Could be extended to Windows/Linux in the future

### Flag File
- Location: `~/.gatorrent/.desktop_shortcut_dont_ask`
- **Only** created when user checks "Do not ask again"
- If not present, prompt will appear on every launch
- Gives users flexibility to decide later without being nagged permanently

## User Experience

### Prompt Dialog
```
Title: "Create Desktop Shortcut?"

Message: 
"Would you like to create a desktop shortcut for easy access to Gatorrent?

This will create a clickable app icon on your Desktop."

Checkbox: ☐ Do not ask again

Buttons: [Yes] [No]
```

### Success Confirmation
```
Title: "Shortcut Created!"

Message:
"Desktop shortcut created successfully!

You can now launch Gatorrent by double-clicking the icon on your Desktop."
```

## Testing

### To Test Prompt Behavior
Delete the flag file to enable the prompt again:
```bash
rm ~/.gatorrent/.desktop_shortcut_dont_ask
```

Then launch Gatorrent - the prompt will appear.

### To Test Without Prompt
Create the flag file manually:
```bash
mkdir -p ~/.gatorrent
echo "dont_ask" > ~/.gatorrent/.desktop_shortcut_dont_ask
```

The prompt will not appear on subsequent launches.

## Benefits
1. **User-friendly**: Automatic prompt makes it easy for users to create shortcuts
2. **Non-intrusive**: Prompt repeats until user creates shortcut OR checks "do not ask again"
3. **Flexible**: Users can decide later without being permanently dismissed
4. **Optional**: Users can permanently disable the prompt with a checkbox
5. **Smart**: Checks if shortcut already exists before creating

## Technical Notes
- Requires `Gatorrent.app` to exist in the same directory as the splash screen
- Uses macOS Finder's alias system (not symbolic links)
- Gracefully handles errors if shortcut creation fails
