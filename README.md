# Hydroniq 

### AI-Powered Water Intelligence Platform

Hydroniq is an open-source platform designed to help communities report water-related problems, track complaints, and support better water management. It aims to reduce repetitive reporting and monitoring work through a structured workflow and AI-assisted analysis.

##  Why Hydroniq?

Water leakage, broken handpumps, and other water infrastructure problems can waste valuable resources and affect communities. Hydroniq provides a central place to report these issues and monitor their progress.

## ✨ Features

- **Water Problem Reporting:** Submit reports about leaking taps, broken handpumps, and other water-related issues.
- **Report Tracking:** View submitted reports and track their status.
- **Dashboard:** Monitor total reports, pending complaints, and resolved issues.
- **Impact Analytics:** Explore reports grouped by issue type.
- **Area Monitoring:** Support location-based monitoring using state and district information.
- **AI-Assisted Analysis:** Use a local Gemma model through Ollama to suggest issue categories, summarize reports, identify missing details, and recommend next steps.
- **Human Review:** AI-generated suggestions are not treated as verified facts or official decisions.

## 🛠️ Tech Stack

- **Frontend:** React, Vite, JavaScript, CSS
- **Backend:** Python, FastAPI
- **Database:** MongoDB Atlas
- **AI:** Gemma 3 (4B) through Ollama
- **Deployment:** Vercel (frontend), Render (backend)

## 🔗 Live Demo

- **Web Application:** https://hydroniq-theta.vercel.app
- **Backend API:** https://hydroniq-api.onrender.com
- **API Documentation:** https://hydroniq-api.onrender.com/docs

> Note: The hosted backend and database support report management. The Ollama/Gemma analysis currently requires a machine where the local model is running; hosted AI analysis may be unavailable.

## 🚀 Project Workflow

1. A community member submits a water problem report.
2. The backend validates and stores the report in MongoDB.
3. The dashboard displays report statistics.
4. Reports can be reviewed and their statuses updated.
5. The local AI model can assist with report analysis when available.

## ⚙️ Backend Setup

1. Copy `backend/.env.example` to `backend/.env` and set `MONGODB_URI`, `YAGMAIL_USER`, and `YAGMAIL_PASSWORD`. Use a Gmail app password for Yagmail.
2. Install backend dependencies with `pip install -r backend/requirements.txt`.
3. Check connectivity with `python backend/test_db.py`.
4. Seed sample reports with `python backend/seed_demo_data.py`.
5. Start the API with `cd backend && uvicorn main:app --reload`.

Reporters must provide an email address. Hydroniq emails the reporter their report details and tracking ID; if email delivery fails, the report remains saved and the frontend still shows the receipt.
The seed command is safe to rerun and creates clearly labeled demo reports; dashboard totals include them while identifying them as samples.
Keep database and email credentials in `backend/.env`; do not commit them to `.env.example`.

## 🚀 Deploying Frontend and Backend to Vercel

Deploy these as **two Vercel projects** from the same Git repository:

1. **Deploy the backend:** create a Vercel project from this repository and set its Root Directory to `backend`. Vercel detects the FastAPI app in `main.py`. Add `MONGODB_URI`, `MONGODB_DATABASE`, `YAGMAIL_USER`, and `YAGMAIL_PASSWORD` under the backend project's **Settings → Environment Variables**, then deploy.
2. Copy the backend deployment's domain from its **Settings → Domains**, for example `https://your-backend.vercel.app`. Use only the origin; do not append `/api` or another path.
3. **Configure the frontend:** create a second Vercel project from the same repository, set its Root Directory to `frontend`, and use the Vite framework preset. In the frontend project's **Settings → Environment Variables**, add:
   - **Name:** `BACKEND_API_URL`
   - **Value:** the backend origin copied in step 2
   - **Environments:** select **Production** and **Preview** if you use preview deployments.
4. Save the variable and redeploy the frontend so the deployment can use it. Do not name this variable `VITE_BACKEND_API_URL`; the Node.js proxy reads `BACKEND_API_URL` server-side.
5. The frontend's Node.js function at `frontend/api/proxy.js` forwards `/api/*` requests to the backend. `frontend/vercel.json` configures the routing; no backend URL is exposed to browser code.
6. For local development, no frontend `.env` file is needed. Run the FastAPI server on port `8000` and the Vite dev server; Vite proxies `/api` requests to FastAPI.

## 🌱 Open Source and Social Impact

Hydroniq explores how open-source AI can help reduce repetitive administrative work while supporting water conservation and community reporting.

By keeping the project open source, developers can inspect the implementation, suggest improvements, and adapt the platform to other communities and locations.



## 👥 Team

We collaborated on Hydroniq, combining our ideas and development efforts to build an AI-powered water problem reporting platform.

- [**MD Nawedullah Saif**](https://github.com/mdnawedullah09) — Co-Developer
- [**Jaya Patel**](https://github.com/jaya030888) — Co-Developer

We shared responsibility for turning Hydroniq from an idea into a working application, focusing on community welfare, water conservation, and open-source AI.


## 📌 Future Improvements

- Improve deployment support for AI-assisted analysis.
- Add more location-based insights.
- Improve accessibility and mobile responsiveness.
- Explore integrations that help communities coordinate water infrastructure repairs.
