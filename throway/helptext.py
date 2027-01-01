"""throway/helptext.py — the help topics in plain words, for people (1.99.20).

Shown on top of the HTML page of a topic. Agents and scripts never see these
lines: they get the body from HELP, unchanged. Values in braces come from
contract.limits(), as in HELP. Rules for the wording: docs/UX.md."""
from throway import config

PLAIN = {
    "overview": (
        "Drop a file, get a link, pass it on. The link stops working by itself.",
        "You can share files, folders, notes, lists of links and photo galleries. No account needed.",
        "Anyone who has the link can open it, change it or delete it. Links are long and random, so nobody finds them by chance.",
        "Nothing is kept for long. Keep your own copy of anything important."),
    "files": (
        "Choose a file or drop it on the start page. It is uploaded right away and you get a link.",
        "A file can have up to {MAX_FILE_MB} MB, audio up to {AUDIO_MAX_FILE_MB} MB. It stays {TTL_HOURS} hours, with a free account up to {FILE_LONG}.",
        "Keep sets when the link ends. Views ends it after a number of visits. Custom link lets you choose the last part of the address.",
        "You can change these options after the upload, too."),
    "secret": (
        "Choose Note on the start page and write. The text is encrypted in your browser before it is sent.",
        "The key is part of the link. The server never sees it and cannot read the note.",
        "By default the note can be opened once, then it is gone.",
        "If the link is lost, the note is lost. Nobody can restore it."),
    "bundles": (
        "Several files uploaded together get one link.",
        "If one of them is called index.html, the link opens it as a small website.",
        "To add or change files later, tick Folder before you upload."),
    "dirs": (
        "A folder holds several files under one link. Files can be added, changed and removed at any time.",
        "It stays {DIR_LONG}, and every change starts that time again, up to {DIR_TOTAL} in total.",
        "Anyone with the link can change the folder. The history shows what changed.",
        "Everything can be downloaded at once as a zip file."),
    "markdown": (
        "Markdown is plain text with simple marks: # for a heading, - for a list.",
        "A file ending in .md opens as a formatted page.",
        "Use the pencil to edit it in the browser."),
    "view": (
        "Images, text, PDF, audio and video open in the browser. Other files are downloaded.",
        "The symbols on top of the page edit, download or copy the link.",
        "A web page from a stranger shows a warning first."),
    "edit": (
        "Open a text file and choose the pencil, or press e.",
        "If somebody else changed the file meanwhile, you are told before anything is overwritten.",
        "Images and other files cannot be edited. Upload them again."),
    "delete": (
        "After an upload, choose the bin under the link. In a folder, every file has one.",
        "What you delete is gone at once and cannot be restored.",
        "Anyone with the link can do this.",
        "You do not have to clean up, everything ends by itself."),
    "limits": (
        "A file can have up to {MAX_FILE_MB} MB, audio up to {AUDIO_MAX_FILE_MB} MB.",
        "Files stay {TTL_HOURS} hours, with a free account up to {FILE_LONG}. Folders stay {DIR_LONG} after the last change.",
        "When space runs out, the oldest files go first."),
    "account": (
        "You do not need an account to share.",
        "With a free account your files can stay up to {FILE_LONG} instead of {TTL_HOURS} hours.",
        "Register with an email address and a passphrase, then open the link in the email.",
        "Files are not listed in your account. Keep your links."),
    "contract": (
        "This page is for programs. They can read all limits and functions as data.",),
    "errors": (
        "This page is for programs. In the browser, an error says what is wrong and what helps.",),
    "pics": (
        "Create a gallery, pass the link on, and everyone adds their photos.",
        "You get a second link as the admin. With it you hide, delete and sort photos, or delete the whole gallery. It is shown only once, so save it.",
        "Photos stay {PICS_DAYS} days. Location data is removed."),
    "videos": (
        "A video plays in the browser, just open the link.",
        "It can have up to {MAX_FILE_MB} MB.",
        "Videos share a space of their own. When it is full, the oldest one goes first."),
    "audio": (
        "Music and audiobooks play in the browser, just open the link.",
        "A file can have up to {AUDIO_MAX_FILE_MB} MB, about an hour. Upload chapters one by one.",
        "Audio has a space of its own. When it is full, the oldest file goes first."),
    "retention": (
        "The operator of this server can keep files without an end.",
        "Everybody else can choose forever for public uploads. They stay until the space is needed."),
    "comments": (
        "Hold Cmd on a Mac, or Ctrl, and click the spot you want to comment on. Or choose + at the bottom right.",
        "Select text first and + comments on that text.",
        "Anyone with the link can read and write comments.",
        "Private links have comments on, public ones have them off. Comments changes that, before or after the upload."),
    "rendering": (
        "A web page that somebody uploaded anonymously shows a warning before it opens.",
        "Never enter a password on such a page.",
        "Uploaded pages run locked in: they cannot store anything or send forms."),
    "safebrowsing": (
        "Browsers warn of dangerous sites with a red page. This server checks regularly whether it is on that list.",),
    "moderation": (
        "Found something harmful? Choose the flag next to it, or paste the link under Report abuse.",
        "No name or account needed.",
        "After several reports a public upload is hidden until somebody has looked at it."),
}


def plain(key, values):
    """The sentences for a topic, with live values."""
    values = {**values, "FILE_LONG": config.span(config.FILE_ACCOUNT_MAX_TTL), "DIR_LONG": config.span(config.DIR_DEFAULT_AGE)}
    return [line.format(**values) for line in PLAIN.get(key, ())]
