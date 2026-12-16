#!/usr/bin/env python3
"""Save Kenan-Flagler Mail drafts that always end in Dana's exact signature. Never sends.
usage: draft.py drafts.json   [{"to","name","subject","body","attach"(optional)}]
Body ends with the sign-off ("Best,"); the signature comes from private/signature-kf.json
and can't be skipped or changed from here."""
import html, json, pathlib, subprocess, sys
import aptos
aptos.register()
root = next(p for p in pathlib.Path(__file__).resolve().parents if (p / ".claude-plugin/marketplace.json").exists())
prof = json.loads((root / "private/profile.json").read_text())
sig = json.loads((root / "private/signature-kf.json").read_text())["lines"]
SCRIPT = r'''
on run argv
 set {subj, html_, addr, nm, att, sndr} to argv
 with timeout of 90 seconds
 tell application "Mail"
  set msg to make new outgoing message with properties {subject:subj, sender:sndr, visible:false}
  set html content of msg to html_
  tell msg to make new to recipient at end of to recipients with properties {address:addr, name:nm}
  if att is not "" then tell content of msg to make new attachment with properties {file name:(POSIX file att) as alias} at after last paragraph
  delay 2
  save msg
  close msg saving yes
 end tell
 end timeout
end run
'''
BODY = "font-family: Aptos, Arial, Helvetica, sans-serif; font-size: 12pt; color: rgb(0,0,0);"
TNR = "margin:0; font-family: 'Times New Roman', serif; font-size: 12pt;"
def to_html(body):
    out = []
    for block in body.strip().split("\n\n"):
        ls = block.split("\n")
        if all(l.startswith("- ") for l in ls):
            out.append(f'<ul style="{BODY}">' + "".join(f"<li>{html.escape(l[2:])}</li>" for l in ls) + "</ul>")
        else:
            out.append(f'<p style="{BODY}">' + "<br>".join(html.escape(l) for l in ls) + "</p>")
    n, deg, sch, contact = sig
    mail, phone = [x.strip() for x in contact.split(" ; ")]
    out += [f'<div style="{TNR} font-size: 16pt; color: black;"><b>{n}</b></div>', f'<div style="{TNR} color: rgb(36,36,36);"><i>{deg}</i></div>',
            f'<div style="{TNR} color: black;">{sch}</div>',
            f'<div style="{TNR}"><a href="mailto:{mail}" style="color: rgb(70,120,134);"><u>{mail}</u></a><span style="color: black;"> ; </span><span style="color: rgb(15,108,189);">{phone}</span></div>']
    return "".join(out)
CHECK = r'''
on run argv
 set {subj, addr} to argv
 with timeout of 90 seconds
 tell application "Mail"
  repeat with k from 1 to 8
   set ms to (messages of mailbox "Drafts" of account "Kenan-Flagler" whose subject is subj)
   repeat with m in ms
    set rs to (address of to recipients of m)
    if rs contains addr and (date sent of m) > ((current date) - 600) then return ((id of m) as string) & linefeed & (count of mail attachments of m) & linefeed & (content of m)
   end repeat
   delay 3
  end repeat
  return "NOTFOUND"
 end tell
 end timeout
end run
'''
def osa(script, *a): return subprocess.run(["osascript", "-", *a], input=script, capture_output=True, text=True)
bad = 0
for d in json.load(open(sys.argv[1])):
    att = d.get("attach", "")
    if att and not pathlib.Path(att).exists(): print("NO RESUME", d["name"]); bad += 1; continue
    r = osa(SCRIPT, d["subject"], to_html(d["body"]), d["to"], d["name"], att, prof["outreach_sender"])
    if r.returncode: print("FAIL", d["name"], r.stderr.strip()); bad += 1; continue
    c = osa(CHECK, d["subject"], d["to"]).stdout
    ok = all(l in c for l in sig) and (not att or c.split("\n")[1:2] == ["1"])
    print("OK " if ok else "CHECK", d["name"], "| id", c.split("\n")[0], "| attachments", (c.split("\n")+["",""])[1]); bad += (not ok)
sys.exit(bool(bad))
