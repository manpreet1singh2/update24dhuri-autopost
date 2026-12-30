# Setup (ek baar, ~20 minute)

## 1. GitHub repo
```
git init -b main && git add -A && git commit -m "Update24 Dhuri"
gh repo create update24dhuri-autopost --private --source . --push
```
Private repo me Actions free minutes (2000/month) kaafi hain: 2 reels × ~10 min × 30 din ≈ 600 min. Public repo me unlimited.
Settings → Actions → General → Workflow permissions: **Read and write**.

## 2. Instagram ko API ke liye taiyaar karo
1. @update24dhuri ko **Professional (Business/Creator)** account banao aur use ek **Facebook Page** se jodo (Instagram → Settings → Account type and tools → Page connect).
2. developers.facebook.com → Create App (type: Business). Products me *Instagram* / *Facebook Login for Business* jodo.
3. Business Settings → Users → **System users** → naya System User (Admin) → Assets me apna Page + Instagram account add karo → *Generate token*. Permissions: `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`, `business_management`. Token expiry: **Never** (agar option ho).
4. Token ko repo secret `META_ACCESS_TOKEN` me daalo. Account ID code khud dhoondhta hai (username `update24dhuri` se); chaho to `IG_USER_ID` bhi daal sakte ho.

## 3. Writing model (free)
openrouter.ai par free account → API key → secret `OPENROUTER_API_KEY`. Default model `openrouter/free`. Bina iske sirf 6 hath-likhi scripts chalengi, to variety kam hogi.

## 4. Test
Actions → *Daily reels* → Run workflow → `dry_run` ✔. Artifacts me `reel` download karke video dekho. Phir `python -m dhuri check-meta` jaisa check ke liye ek baar bina dry_run ke chalao.

## Optional
`IG_LOCATION_ID`: Instagram location tag (Dhuri) ka Facebook Place ID. Na doge to code khud dhoondhne ki koshish karega, nahi mila to bina tag ke post hoga.

## Dhyan do
- Reels roz 2 hi jaati hain; GitHub cron kabhi 10–60 min late ho sakta hai.
- Weekly health check `data/maintenance.md` me likhta hai (token expiry, feed band hona, kam posts).
- Videos AI-generated hain; caption/label me yeh bataya jaata hai.
