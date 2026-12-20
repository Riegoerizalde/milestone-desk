#!/usr/bin/env python3
"""MilestoneDesk app: CLI + local web dashboard over the Studionet contract.

Reads need no key. Writes use a key file you point at with --key-file
(default: the GenLayer Portal agent wallet); the key is read at call time
and never printed or sent anywhere except as a local signature.
"""
import argparse, json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from eth_account import Account
from genlayer_py import create_client, studionet

DEFAULT_CONTRACT = "0x13c31201d0685dEF461146dc88cC01216eB0Ad33"
WRITES = {"create_program", "add_milestone", "submit_evidence", "review", "finalize"}

def make_client(key_file=None):
    # the SDK wants an account even for reads; a throwaway one is enough
    account = Account.from_key(Path(key_file).expanduser().read_text().strip()) if key_file else Account.create()
    return create_client(chain=studionet, account=account), account

def hx(x):
    x = x.hex() if isinstance(x, (bytes, bytearray)) else str(x)
    return x if x.startswith("0x") else "0x" + x

def read_all(client, contract):
    return json.loads(client.read_contract(address=contract, function_name="get_all", args=[]))

def do_write(client, account, contract, fn, args):
    if fn not in WRITES:
        raise ValueError(f"write not allowed: {fn}")
    fees = client.estimate_transaction_fees_for_write(
        address=contract, function_name=fn, account=account, args=args)
    tx = hx(client.write_contract(address=contract, function_name=fn,
                                  account=account, args=args, fees=fees))
    receipt = client.wait_for_transaction_receipt(
        transaction_hash=tx, wait_until="decided", interval=3000, retries=40)
    return {"tx": tx, "lifecycle": receipt.get("lifecycle") if isinstance(receipt, dict) else None}

PAGE = """<!doctype html><meta charset=utf-8><title>MilestoneDesk</title>
<style>body{font-family:system-ui;max-width:860px;margin:2rem auto;padding:0 1rem;line-height:1.5}
.card{border:1px solid #ccc;border-radius:12px;padding:1rem;margin:1rem 0}
.b{padding:.1rem .5rem;border-radius:99px;background:#eee} .MET{background:#c8e6c9}
.PARTIAL{background:#ffe0b2}.UNMET{background:#ffcdd2}code{word-break:break-all}
input,textarea{width:100%;margin:.2rem 0 .6rem;padding:.5rem}button{padding:.5rem 1rem}</style>
<h1>MilestoneDesk</h1><p>Grant milestones reviewed against a rubric that was frozen
before the work started. GenLayer validators decide each criterion; the contract
does the payout arithmetic.</p><div id=app>Loading the contract…</div>
<h2>Act on the contract</h2>
<label>Action <select id=fn><option>create_program</option><option>add_milestone</option>
<option>submit_evidence</option><option>review</option><option>finalize</option></select></label>
<label>Arguments as a JSON array<textarea id=args rows=3>[1]</textarea></label>
<button onclick=act()>Send</button><pre id=out></pre>
<script>
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){const d=await(await fetch('/api/state')).json();
 document.getElementById('app').innerHTML=d.milestones.map(m=>`<div class=card>
 <h3>#${m.id} ${esc(m.title)} <span class=b>${esc(m.status)}</span></h3>
 <p>Amount ${m.amount_units} units · payout ${(m.payout_bps/100).toFixed(2)}% ·
 releasable ${m.releasable_units} · revision ${m.revision}</p><ol>
 ${m.criteria.map((c,i)=>`<li>${esc(c)} ${m.verdicts[i]?`<span class="b ${m.verdicts[i]}">${m.verdicts[i]}</span>`:''}</li>`).join('')}</ol>
 <p><b>Evidence:</b> ${esc(m.evidence_text||'—')}</p>
 <p><b>Review history:</b> ${m.history.map(h=>'r'+h.revision+' '+h.verdicts.join('/')+' ('+(h.payout_bps/100)+'%)').join(' · ')||'—'}</p></div>`).join('')
 ||'<p>No milestones yet.</p>';}
async function act(){const out=document.getElementById('out');out.textContent='Waiting for consensus…';
 const r=await fetch('/api/call',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({fn:document.getElementById('fn').value,args:JSON.parse(document.getElementById('args').value)})});
 out.textContent=JSON.stringify(await r.json(),null,2);load();}
load();
</script>"""

def serve(contract, key_file, port):
    client, account = make_client(key_file)
    class H(BaseHTTPRequestHandler):
        def _send(self, body, ctype="application/json"):
            b = body if isinstance(body, bytes) else body.encode()
            self.send_response(200); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path == "/api/state":
                self._send(json.dumps(read_all(client, contract)))
            else:
                self._send(PAGE, "text/html; charset=utf-8")
        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            try:
                self._send(json.dumps(do_write(client, account, contract, d["fn"], d["args"])))
            except Exception as e:
                self._send(json.dumps({"error": str(e)[:500]}))
        def log_message(self, *a): pass
    print(f"MilestoneDesk on http://127.0.0.1:{port}  contract {contract}")
    HTTPServer(("127.0.0.1", port), H).serve_forever()

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--contract", default=DEFAULT_CONTRACT)
    p.add_argument("--key-file", default="~/.config/genlayer-portal/wallet.key")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("command", choices=["state", "call", "serve"]); p.add_argument("rest", nargs="*")
    a = p.parse_args()
    if a.command == "serve":
        serve(a.contract, a.key_file, a.port)
    elif a.command == "state":
        c, _ = make_client(); print(json.dumps(read_all(c, a.contract), indent=2))
    else:  # call <fn> '<json args>'
        c, acct = make_client(a.key_file)
        print(json.dumps(do_write(c, acct, a.contract, a.rest[0], json.loads(a.rest[1]))))
