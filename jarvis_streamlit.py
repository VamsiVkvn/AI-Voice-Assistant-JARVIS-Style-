# jarvis_streamlit.py
import os
import platform
import subprocess
import json
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

try:
    import pyttsx3
except Exception:
    pyttsx3 = None


load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not OPENAI_API_KEY:
    st.warning("Set OPENAI_API_KEY in environment or in a .env file.")
    st.stop()


try:
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY)
except Exception as e:
    client = None
    st.error("Could not initialize OpenAI client. Make sure 'openai' Python package is installed and up-to-date.")
    st.write(str(e))
    st.stop()

st.set_page_config(page_title="JARVIS (local)", layout="centered")
st.title("JARVIS — local voice assistant (Streamlit)")

st.markdown("""
**How it works**: speak → audio saved locally → transcribed by OpenAI speech-to-text → intent parsed → action taken (open app, run safe command, or ask LLM).  
**Security**: commands and apps are whitelisted only.
""")

WHITELIST_PATH = Path("app_whitelist.json")
if not WHITELIST_PATH.exists():
    st.error("Missing app_whitelist.json file. Create it as instructed.")
    st.stop()

try:
    with open(WHITELIST_PATH, "r") as f:
        APP_WHITELIST = json.load(f)
except Exception as e:
    st.error(f"Failed to load whitelist: {e}")
    st.stop()

st.write("Press **Record** (microphone) below, speak a short command/question, then stop.")
audio = st.audio_input("Record a short command (a few seconds)")

def transcribe_audio(filepath: str) -> str:
    """Transcribe audio file via OpenAI Speech-to-Text (whisper)."""
    try:
        with open(filepath, "rb") as af:
            
            resp = client.audio.transcriptions.create(model="whisper-1", file=af)
           
            if hasattr(resp, "text"):
                return resp.text
            return resp["text"]
    except Exception as e:
        return f"[Transcription failed: {e}]"

def parse_intent(text: str):
    t = text.lower().strip()
    if t.startswith(("open ", "launch ")):
        return ("open_app", t.split(maxsplit=1)[1])
    if t.startswith(("run ", "execute ")):
        return ("run_cmd", t.split(maxsplit=1)[1])
    
    return ("ask_llm", text)

def open_app(name: str):
    sysplat = platform.system()
    key = name.lower()
    if key not in APP_WHITELIST:
        return f"App '{name}' not whitelisted."
    cmd_entry = APP_WHITELIST[key].get(sysplat)
    if not cmd_entry:
        return f"No entry for platform {sysplat} for app {name}."
    try:
        if sysplat == "Windows":
       
            os.startfile(cmd_entry)
        elif sysplat == "Darwin":
            if cmd_entry.endswith(".app"):
                subprocess.Popen(["open", cmd_entry])
            else:
                subprocess.Popen([cmd_entry])
        else:  
            subprocess.Popen([cmd_entry])
        return f"Launched {name}."
    except Exception as e:
        return f"Failed to launch {name}: {e}"

def run_command(cmd: str):
    SAFE_CMDS = {"ls", "whoami", "pwd", "ipconfig", "ifconfig", "dir"}
    base = cmd.split()[0]
    if base not in SAFE_CMDS:
        return f"Refusing to run unsafe/unknown command: {base}"
    try:
        res = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT, text=True, timeout=10)
        return res
    except subprocess.CalledProcessError as e:
        return f"Command failed: {e.output}"
    except Exception as e:
        return f"Error running command: {e}"

def ask_llm(prompt: str):
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role":"user", "content": prompt}],
            max_tokens=400
        )
        if hasattr(resp, "choices"):
            return resp.choices[0].message.content
        return resp["choices"][0]["message"]["content"]
    except Exception as e:
        return f"LLM call failed: {e}"

def speak_text(text: str):
   
    sysplat = platform.system()
    try:
        if sysplat == "Darwin":  
            subprocess.Popen(["say", text])
            return
        elif sysplat == "Windows":
      
            ps = f"""Add-Type –AssemblyName System.speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{text}')"""
            subprocess.Popen(["powershell", "-Command", ps])
            return
    except Exception:
        pass
    if pyttsx3:
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    else:
        st.write("No TTS available. Install pyttsx3 or enable OS TTS.")
if audio is not None:
    
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio.getbuffer())
        tmp_path = f.name

    st.success(f"Saved audio to {tmp_path}")
    st.subheader("Transcribing...")
    transcript = transcribe_audio(tmp_path)
    st.markdown(f"**Transcript:** {transcript}")

    intent, payload = parse_intent(transcript)
    st.info(f"Detected intent: `{intent}`  — payload: `{payload}`")

    output = ""
    if intent == "open_app":
        output = open_app(payload)
    elif intent == "run_cmd":
        output = run_command(payload)
    else:
        output = ask_llm(payload)

    st.subheader("Output")
    st.write(output)

    if st.button("Speak output"):
        speak_text(str(output))

    
    try:
        Path(tmp_path).unlink(missing_ok=True)
    except Exception:
        pass
st.write("---")
st.subheader("Test / Debug")
col1, col2 = st.columns(2)
with col1:
    typed = st.text_input("Type a command/question to test the LLM or app open", "")
    if st.button("Run typed"):
        if typed.strip() == "":
            st.write("Type something.")
        else:
            it, pl = parse_intent(typed)
            if it == "open_app":
                st.write(open_app(pl))
            elif it == "run_cmd":
                st.write(run_command(pl))
            else:
                st.write(ask_llm(pl))

with col2:
    st.write("Whitelisted apps (from app_whitelist.json):")
    st.write(APP_WHITELIST)
