# Building the Windows executable

1. Install Python 3.13 or later and [uv](https://docs.astral.sh/uv/).
2. Open PowerShell in the project directory and install the project dependencies,
   including PyInstaller:

   ```powershell
   uv sync
   ```

3. Close any running instance of `VocabularyServer.exe`, then build:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --distpath . vocabulary.spec
```

The spec builds a single `VocabularyServer.exe` in the project directory and
bundles the application code and templates. Rebuild after changing Python code
or templates; the executable does not pick up those changes automatically.

Run `VocabularyServer.exe` from this folder. It opens the local server in a
browser; close its console window to stop it. Vocabulary JSON files,
`subscribers.db`, the `media` and `audio` folders, and the optional `.env` file
remain alongside the executable rather than being bundled. Keep the needed data
files with the executable when moving it; `.env` and the database may contain
private information.

## Browsing vocabulary

Use Search word and Category together to filter words in the selected learning
level. Sort by keeps the original order by default, or sorts alphabetically by
word or by category (then by word). The category selection resets when the
learning level changes.

## Importing vocabulary

On the Add Word page, choose a level JSON file and its destination level, then
select **Import JSON**. Words are merged by category; existing words are kept
and duplicate words within each category are skipped regardless of case. The
same word in different categories is preserved. A missing level
file is created beside the executable. Importing JSON does not copy referenced
media files or the subscriber database; transfer those separately if needed.

## Copy Credentials

Copy-Item C:\Users\user2\Desktop\vocabulary-api-server\.env C:\Users\user2\Desktop\.env