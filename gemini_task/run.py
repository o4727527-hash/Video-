import os,json,base64,glob,time,subprocess,urllib.request,urllib.error
KEY=os.environ["GEMINI_API_KEY"]
MODELS=["gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash","gemini-3.5-flash"]
def call(parts,js=False):
    body={"contents":[{"role":"user","parts":parts}],"generationConfig":{"maxOutputTokens":60000}}
    if js: body["generationConfig"]["responseMimeType"]="application/json"
    for attempt in range(3):
        for m in MODELS:
            try:
                r=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEY})
                d=json.load(urllib.request.urlopen(r,timeout=900))
                t="".join(p.get("text","") for p in d["candidates"][0]["content"]["parts"] if not p.get("thought"))
                if t: print("model",m); return t
            except urllib.error.HTTPError as e: print(m,e.code,e.read()[:300])
            except Exception as e: print(m,repr(e)[:300])
        time.sleep(60)
    raise SystemExit("Gemini failed")
brief=open("gemini_task/brief.txt",encoding="utf-8").read()
ref={"file_data":{"file_uri":"https://www.youtube.com/watch?v=oIRaT4a3mLU"}}
parts=[{"text":"VIDEO 1 = reference Short."},ref]
if os.path.exists("ours.mp4"):
    subprocess.run("ffmpeg -y -loglevel error -i ours.mp4 -vf scale=540:-2 -b:v 900k ours_s.mp4",shell=True,check=True)
    parts+=[{"text":"VIDEO 2 = latest output of our 2030 workflow."},{"inline_data":{"mime_type":"video/mp4","data":base64.b64encode(open("ours_s.mp4","rb").read()).decode()}}]
code="".join(f"\n===== {f} =====\n"+open(f,encoding="utf-8").read() for f in [".github/workflows/2030.yml"]+sorted(glob.glob("pipeline_2030/*.py")+glob.glob("pipeline_2030/render/*.mjs")+glob.glob("pipeline_2030/render/*.html")))
a=call(parts+[{"text":brief+"\n\nDo PHASE 1 (second-by-second table and summary) and PHASE 2 (diagnosis table naming file and function). Write in Arabic. State only what you actually saw or heard.\n\nCODE:"+code}])
open("gemini_task/analysis.md","w",encoding="utf-8").write(a)
e=call([{"text":brief+"\n\nANALYSIS:\n"+a+"\n\nCODE:"+code+"""

Now do PHASE 3: implement the most impactful changes (What If topics and script, seamless loop, style closer to the reference).
Do not rename files, output fields, commit messages or release tags used for publishing. Do not edit other workflows. No API keys in code.
Return JSON only: {"summary":"arabic","edits":[{"file":"path","old":"exact unique substring of current file","new":"replacement"}]}"""}],js=True)
open("gemini_task/edits.json","w",encoding="utf-8").write(e)
