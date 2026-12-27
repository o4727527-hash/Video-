import os,json,base64,subprocess,urllib.request,time
KEY=os.environ["GEMINI_API_KEY"]
d=float(subprocess.check_output("ffprobe -v error -show_entries format=duration -of csv=p=0 ours.mp4",shell=True))
subprocess.run(f'ffmpeg -y -loglevel error -i ours.mp4 -vf "fps=8/{d},scale=270:-1,tile=4x2" -frames:v 1 gemini_task/sheet.jpg',shell=True,check=True)
body={"contents":[{"parts":[{"text":"VIDEO 1 = reference."},{"file_data":{"file_uri":"https://www.youtube.com/watch?v=oIRaT4a3mLU"}},{"text":"VIDEO 2 = our test render (short test mode)."},{"inline_data":{"mime_type":"video/mp4","data":base64.b64encode(open("ours.mp4","rb").read()).decode()}},{"text":"Honestly score VIDEO 2 against VIDEO 1's STYLE from 10: hook, pacing, camera, motion, 3D drawings, colors/lighting, text, audio. Note whether first and last frames match and any broken or overlapping visuals. Arabic, short table."}]}]}
for m in ["gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash","gemini-3.5-flash"]:
    try:
        r=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":KEY})
        t=json.load(urllib.request.urlopen(r,timeout=900))["candidates"][0]["content"]["parts"]
        open("gemini_task/review.md","w").write(m+"\n"+"".join(p.get("text","") for p in t if not p.get("thought")));break
    except Exception as e: print(m,e);time.sleep(30)
else: raise SystemExit("failed")
