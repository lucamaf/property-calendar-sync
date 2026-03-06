# Google Cloud Project Setup

This guide walks you through creating a Google Cloud project and enabling the Calendar API so that Property Calendar Sync can write events to your Google Calendar.

---

## Step 1 – Create a Google Cloud Project

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Click **Select a project** → **New Project**.
3. Give it a name (e.g., `property-calendar-sync`) and click **Create**.

---

## Step 2 – Enable the Google Calendar API

1. In the left navigation, go to **APIs & Services → Library**.
2. Search for **Google Calendar API**.
3. Click **Enable**.

---

## Step 3 – Create OAuth2 Credentials

1. Go to **APIs & Services → Credentials**.
2. Click **Create Credentials → OAuth client ID**.
3. If prompted, configure the **OAuth consent screen**:
   - Choose **External** (or Internal for G Suite).
   - Fill in **App name**, **User support email**, and **Developer contact email**.
   - Click **Save and Continue** through the remaining steps.
4. Back in **Create OAuth client ID**:
   - Application type: **Desktop app**
   - Name: `Property Calendar Sync`
   - Click **Create**.
5. Click **Download JSON** and save the file as `credentials.json` in the project root
   (it is excluded from git via `.gitignore`).

Alternatively, you can copy the **Client ID** and **Client Secret** values and set them as environment variables:

```env
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

---

## Step 4 – Add Test Users (External apps only)

If you chose **External** on the consent screen and the app is in *Testing* status:

1. Go to **APIs & Services → OAuth consent screen**.
2. Under **Test users**, click **Add Users**.
3. Add your Google account email address.
4. Click **Save**.

---

## Step 5 – Run the Application

The first time you run `python src/main.py sync`, a browser window will open asking you to authorise the application. After you approve, a `token.json` file is saved locally so subsequent runs do not require re-authorisation.

```bash
python src/main.py sync
```

---

## Revoking Access

To revoke the application's access:

1. Visit [myaccount.google.com/permissions](https://myaccount.google.com/permissions).
2. Find **Property Calendar Sync** and click **Remove Access**.
3. Delete your local `token.json` file.
