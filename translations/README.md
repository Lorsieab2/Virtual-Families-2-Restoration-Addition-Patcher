# Translations

This is the public folder for **Virtual Families 2** translations made by players. Every file here
is one language, named with its language code: `fr.tsv` (French), `es.tsv` (Spanish),
`pt-BR.tsv` (Brazilian Portuguese), `ja.tsv` (Japanese) and so on.

Anyone can add a translation or improve one. Accepted translations ship with the patcher, and the
translator's credit name is shown in the credits.

## The easy way

1. **Get a file.** To improve a language, open its file in this folder and press the download
   button ("Download raw file"), or use the patcher's **Download from GitHub...** button (Tools tab,
   **Translations...**), which lists this folder and installs the ones you pick (only files recorded
   as scanned clean in `manifest.json`, see "What happens next"). To start a new
   language, press **Make a translation...** in the same window: it writes the English template
   (every line of the game and of the patches, with the room each one has) and opens an editor.
2. **Translate it** with any text editor (Notepad is fine) or a spreadsheet. Fill in the
   **Translation** column only; leave **Key** and **English** exactly as they are. Save it as
   **UTF-8** text, named `<language code>.tsv` (see "File names" below if that language is
   already here).
3. **Upload it.** Press **Share on GitHub...** in the patcher's Translations window (it asks you first,
   then for the credit name you want shown, and opens this page), or come back to this folder on GitHub
   yourself and choose **Add file → Upload files**, drop your file in, and press **Propose changes**.
   You need a free GitHub account: https://github.com/signup. If you cannot change this repository yourself,
   GitHub copies it for you and opens a pull request automatically; you do not need to know git.

A robot then checks the file and writes the result on your pull request (see "What happens next").

## Before you share: please read

This is the notice the patcher's **Share** button shows, and it applies to uploading here too:

> This button allows you to share your game translation to the patcher's Public Github. IF ACCEPTED, everyone who uses this patcher will be able to see your translation in the game and your username will be included in the credits. Please DO NOT put ANY PRIVATE DETAILS YOU DO NOT WANT TO MAKE PUBLIC!
>
> Email addresses are never saved and are rejected from translation files.
>
> This feature is meant to be a community collaboration tool for game modding only.
>
> You will need a Github account to proceed. Continue?

Every file shared here is also **sent to VirusTotal** to be checked for viruses, and VirusTotal's
partners (security companies) can see the files sent to it. That is one more reason never to put
private details in a translation file.

## Your credit name

The credit is the **@translator** row near the top of the file. Type the name you want shown in
the credits in its **Translation** column (the third column), for example:

```
@translator		Marie (Lyon)
```

- Use a nickname or your GitHub username: plain text, at most 60 letters.
- **Never put an email address in it** (or anywhere in the file). A file with an email address is
  rejected, and the check names the line so you can remove it.
- Leave it empty if you do not want a credit.

## File names

Shared translations land in this folder as `<language code>.tsv`, for example `fr.tsv`.

If that language already has a file, **no one's file is overwritten**: yours is named
`<language code>-<credit slug>.tsv` instead, for example `fr-marie-lyon.tsv` for the credit name
"Marie (Lyon)". The credit slug is your credit name in plain ASCII, lower-case, using only `a-z`,
`0-9` and `-`, at most 40 characters (`anonymous` when there is no credit name). If that name is
taken too, a number is added: `fr-marie-lyon-2.tsv`, `fr-marie-lyon-3.tsv`... The patcher's Share
button picks the name for you.

You may improve your own file under its own name. A pull request that replaces a file credited to
someone else is refused, and the check says which `<language code>-<credit slug>.tsv` name to use.

## Test files

A file whose language name (`@language`) or credit name (`@translator`) starts with `(TEST)` is a
test file. Test files may be shared here to try the checks out, but they are **never packaged into
a release** of the patcher. Every other accepted translation may ship with the patcher.

## The format, in short

A translation is a tab-separated table: `Key`, `English`, `Translation`, `Notes`. It is the same
format every patcher in this family uses (the Virtual Villagers Fun Patcher's
`docs/translation-file-format.md`, version 1). The rows starting with `@` describe the file:

| Row | Translation column |
|---|---|
| `@format` | `1` |
| `@game` | (optional: the game's name in your language) |
| `@language` | the language's own name, e.g. `Français` |
| `@code` | the language code, the same as the file name, e.g. `fr` |
| `@translator` | your credit name (optional, never an email) |

Things to keep in a translation:

- **Placeholders** like `%d` and `%s`: the same ones, in the same order.
- **Names in braces** like `{name}`: every one the English has, spelled the same.
- **Percent signs:** only the placeholders the line's own English has count as placeholders. Any other `%` is
  plain text, so write a percent sign as you normally would: `2 %`, `2 %` (no-break space), `50 % de réduction`.
  Where the game formats a line with printf, the patcher hands it each such `%` as `%%`, so it still shows one `%`
  (the extra byte counts toward the line's room); anywhere else it is shown as you wrote it. `%%` shows as two
  percent signs unless the English has `%%` itself.
- `\n` is a line break; write `{{` `}}` for braces.
- **Choices by person or number** are allowed:
  `{%1: m=Il est content | f=Elle est contente | o=Iel est content·e}` picks by the person's sex
  (m, f, o), and `%d {%1: one=pomme | other=pommes}` picks by the number (your language's plural
  forms: zero, one, two, few, many, other, or an exact `=0`, `=1`...).

## What happens next

When you open the pull request, a check runs on it:

1. **File check.** Only `.tsv` files directly in this folder, at most 2 MB, UTF-8 text, can be
   shared (never a name Windows keeps for a device, such as `con.tsv` or `nul.tsv`), and a
   translation pull request may change only translation files.
2. **Format check.** The file is read as data (never run) and checked: its rows, keys,
   placeholders and choices, the language code, and that there is no email address anywhere.
   The result is written on your pull request, naming each line to fix.

You can fix the file and upload it again to the same pull request; the check runs again.

The owner accepts a translation by merging it. Then every push to main **scans it with
VirusTotal** where its SHA-256 is not yet recorded clean, and looks every recorded SHA-256 up on
VirusTotal again: if any virus scanner reports it as malicious or suspicious, VirusTotal does not
know it, or the scan could not run at all, it is left out. Each clean, valid file
is recorded in `manifest.json` with its SHA-256, scan date and verdict. `manifest.json` is updated
only from that check's scan, through a pull request. The patcher's **Download from GitHub...**
offers only the files recorded clean there, and refuses any file whose SHA-256 is not the recorded
one.

`translation-record.yml` pushes nothing (the branch ruleset refuses the workflow's own pushes): it fails when
the regenerated manifest differs from the committed one, and keeps the regenerated file as the run's
`translation-manifest` artifact. Commit that file as `translations/manifest.json` through a pull request, or
run `VT_API_KEY=<key> python -I scripts/translation_record.py` in a full clone and commit the result. You can
also start the workflow by hand (Actions, Translation record, Run workflow).

The **accept-translation** label does nothing on a pull request: the pull request's check runs
with a read-only token and no secrets (GitHub no longer gives a pull request's checks write access
or keys), so it cannot scan, and the owner accepts a translation by merging it. Its result is
written on the pull request by a second workflow, `translations-comment.yml`, which reads it as
data only; a pull request that changes anything outside this folder gets no result.

After merging, the owner commits the manifest through a pull request of its own: the one
`translation-record.yml` keeps. The pull request check accepts `manifest.json` only from the owner
and collaborators (exactly as GitHub's pull request event says; never as a rename), and reads it as
data: every entry must be a file in this folder after the merge, with that file's SHA-256 and the
verdict clean, and none may be for a file the same pull request adds or changes (it has no scan
yet). `translation-record.yml` checks it again on main, looking every recorded SHA-256 up on
VirusTotal again. A file whose bytes were recorded
keeps its recorded date, so a manifest regenerated before the merge is still current after it
(unless other translations changed in between).
