# OTP Automation Platform

## Stack
- Backend: Django 5 + DRF + Channels + Celery + Redis + Playwright
- Frontend: Next.js 15 (TypeScript) + App Router
- DB: SQLite (dev) | CAPTCHA: 2captcha + CapSolver

## Structure
```
backend/
  core/           # settings, urls, celery, asgi
  automation/
    models.py     # AutomationTask (UUID pk, status, step, progress, logs, result)
    views.py      # StartAutomation, TaskStatus, TaskList, CancelTask
    tasks.py      # run_automation_task (Celery)
    consumers.py  # AutomationConsumer (WebSocket)
    engine/
      playwright_driver.py  # WebAutomator.run() — main pipeline
      page_analyzer.py      # find reg/login/otp URLs, 3-layer strategy
      form_filler.py        # smart field mapping + human typing
      captcha_solver.py     # detect+solve reCAPTCHA/hCaptcha/Turnstile/FunCaptcha
  phone_validation/
    validators.py  # validate_phone() using phonenumbers lib
frontend/
  app/page.tsx                  # dashboard
  app/automation/[id]/page.tsx  # task detail + live progress
  components/PhoneValidator.tsx
  components/ProgressTracker.tsx
  lib/api.ts
```

## API
- POST `/api/automation/start/` → {url, phone, country_code, email?, password?, username?}
- GET  `/api/automation/status/<id>/`
- GET  `/api/automation/list/`
- POST `/api/automation/cancel/<id>/`
- POST `/api/phone/validate/`
- WS   `ws://.../ws/automation/<id>/`

## Pipeline (WebAutomator.run)
1. Launch stealth Chromium (stealth JS + random UA)
2. Analyze page type (register/login/otp/unknown)
3. Navigate to reg/login URL → FormFiller.fill() → CAPTCHA → submit
4. Find OTP page
5. fill_phone() → click "Send OTP" button
6. Return {final_url, page_title, phone_used, otp_triggered}

## Key Patterns
- Progress updates: `_progress(task, step, %, log)` → saves DB + WebSocket group_send
- Celery task: `run_automation_task.delay(task_id, user_data)` in views.py
- WS channel group: `automation_{task_id}`
- FormFiller classifies fields by: name+id+placeholder+autocomplete+aria-label
- Human typing: 40–120ms delay per char
- Auto-generates missing credentials via Faker

## Run
```bash
docker-compose up --build   # first time
docker-compose up           # after
```
Frontend: http://localhost:3000 | Backend: http://localhost:8000

## .env keys
REDIS_URL, TWOCAPTCHA_API_KEY, CAPSOLVER_API_KEY, PLAYWRIGHT_HEADLESS, USE_PROXY, PROXY_URL
