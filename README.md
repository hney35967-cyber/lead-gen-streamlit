# Lead Qualification & Booking Agent — Streamlit + Grok (xAI)

## Local run
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then edit it
streamlit run app.py
```

## Push to GitHub
```bash
git init && git add . && git commit -m "Lead agent MVP"
git branch -M main
git remote add origin https://github.com/<your-username>/<repo>.git
git push -u origin main
```
`.gitignore` already excludes `secrets.toml` and the SQLite DB. NEVER commit your API key.

## Deploy on Streamlit Community Cloud
1. share.streamlit.io -> New app -> pick the repo, branch `main`, main file `app.py`.
2. Advanced settings -> Secrets: paste the contents of `secrets.toml.example` with your real `XAI_API_KEY`.
3. Deploy.

## Limits to know
- Streamlit Cloud disk is ephemeral: SQLite data is lost on reboot/redeploy. For real use, move storage to Supabase/Postgres.
- Streamlit is a web UI only; it cannot receive WhatsApp/Twilio webhooks. Use the Node version (or a FastAPI service) for that.
- Replace SAMPLE content in `kb.py` and the mock calendar in `calendar_mock.py` before real use.
