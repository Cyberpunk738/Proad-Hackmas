"""Bounded model-assisted selection of a prevalidated PCB repair.

Codex receives only validated requirements and candidate indices. No raw board
file, brief text, repository path, token or arbitrary command is provided.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def validate_choice(value, options):
    if not isinstance(value,dict) or set(value)!={"choice"}:
        raise ValueError("Expected exactly one choice")
    choice=value["choice"]
    if type(choice) is not int or not 0<= choice < len(options):
        raise ValueError("Model choice outside allowed candidates")
    return choice

def choose(spec, options, timeout=45):
    # The engine already validates the brief and creates all eligible options.
    if not options or len(options)>12:raise ValueError("Invalid number of move candidates")
    home=os.environ.get("PROAD_CODEX_HOME")
    if not home:raise ValueError("Configure PROAD_CODEX_HOME")
    # Never inherit API keys, GitHub credentials, or other application config.
    env={k:os.environ[k] for k in ("PATH","HOME","LANG","LC_ALL","SSL_CERT_FILE","SSL_CERT_DIR") if k in os.environ}
    env["CODEX_HOME"]=home
    prompt=("Select one bounded PCB component movement. Prefer the smallest move that is likely to "
        "resolve the named DRC obstruction without violating the stated dimensions. "
        "Only return the required JSON object. Do not use tools, access files, search, or make changes. "
        "The engineering engine will reroute and independently verify your choice.\n"
        +json.dumps({"requirements":spec,"candidates":[{"index":i,**o} for i,o in enumerate(options)]}))
    with tempfile.TemporaryDirectory(prefix="proad-model-") as tmp:
        directory=Path(tmp)
        schema=directory/"schema.json"; output=directory/"choice.json"
        schema.write_text(json.dumps({"type":"object","properties":{"choice":{"type":"integer"}},
                                     "required":["choice"],"additionalProperties":False}))
        command=["codex","exec","--skip-git-repo-check","--ephemeral","--ignore-user-config",
                 "--ignore-rules","--sandbox","read-only","--disable","shell_tool",
                 "--disable","apps","--disable","skill_search",
                 "-c","approval_policy=\"never\"","-c","web_search=\"disabled\"",
                 "--color","never","--cd",tmp,"--output-schema",str(schema),
                 "--output-last-message",str(output),prompt]
        result=subprocess.run(command,env=env,cwd=tmp,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,
                              text=True,check=False)
        if result.returncode or not output.is_file():
            raise RuntimeError("Codex planning failed: "+result.stderr[-500:])
        return validate_choice(json.loads(output.read_text()),options)

if __name__=="__main__":
    request=json.loads(Path(sys.argv[1]).read_text())
    try:print(json.dumps({"choice":choose(request["spec"],request["options"],request.get("timeout",45))}))
    except Exception as exc:
        print(type(exc).__name__+": "+str(exc)[:600],file=sys.stderr)
        raise SystemExit(1)
