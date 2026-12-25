# Agri Mind admin dashboard (Next.js 16, static export)

Pages: data-source health · market-name review queue (match unknown spellings to a market) · policy events
(approve / correct / reject candidates; models only use approved ones) · model versions · notification delivery stats ·
commodity on/off.

```bash
npm install
NEXT_PUBLIC_API_URL=https://api.example.in npm run build    # writes static files to out/
npm run dev                                                 # http://localhost:3001
```
Login is the same phone OTP as the app; only users with role ADMIN (set in the database) get in. Add the dashboard's
origin to the API's `CORS_ORIGINS`.
