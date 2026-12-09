"""Build a de-identified product-config fixture from a live backup.

Reads one acc-product-config-v3-*.json.orig backup, lifts the content_policy
block and the IMPORTANT line out of the escaped JSON body, and splices them
into a minimal snapshot by raw byte concatenation. json.dump is deliberately
avoided: the body is already JSON-escaped, and re-serialising it would double
the backslashes and change every span length the tool cares about.
"""
import glob
import os
import re
import sys

BSLASH = bytes([92])
R_LOWER = bytes([114])
ESC_R = BSLASH + R_LOWER
ESC_CRLF = ESC_R + bytes([110])

cache = os.path.join(os.path.expanduser("~"), ".workbuddy", "cache")
orig = sorted(glob.glob(os.path.join(cache, "acc-product-config-v3-*.json.orig")))
if not orig:
    sys.exit("no .orig backup found")
raw = open(orig[0], "rb").read()

m = re.search(rb"<content_policy>.*?</content_policy>", raw, re.S)
if not m:
    sys.exit("no content_policy block")
i = raw.find(b"IMPORTANT: Assist")
if i < 0:
    sys.exit("no IMPORTANT line")
j = raw.find(ESC_R, i)
if j < 0:
    j = i + 459

block = m.group(0)
imp = raw[i:j]
if re.search(rb'(?<!\\)"', block) or re.search(rb'(?<!\\)"', imp):
    sys.exit("unexpected bare quote inside the extracted span")

body = (b"You are CodeBuddy Code." + ESC_CRLF + block + ESC_CRLF + ESC_CRLF
        + imp + ESC_CRLF + b"When the user asks for help, point them at /help.")

doc = (b'{\n  "prompts": [\n    {\n      "name": "cli-agent-prompt",\n      "content": "'
       + body
       + b'"\n    }\n  ]\n}\n')

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.normpath(os.path.join(here, "..", "tests", "fixtures", "product-config.sample.json"))
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, "wb").write(doc)
print("wrote", out, len(doc), "bytes")
print("policy span", len(block), "important len", len(imp))