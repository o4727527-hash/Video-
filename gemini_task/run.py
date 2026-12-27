import shutil,subprocess
shutil.copy("art/publish_info.json","gemini_task/publish_info.json")
subprocess.run("gh release create manual-whatif-test video.mp4 -R $GITHUB_REPOSITORY --prerelease --title 'manual whatif test' --notes 'manual upload'",shell=True,check=True)
