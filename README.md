# Graded Pairwise Comparison (GPC)

This folder contains a standalone Streamlit application for human comparison of two machine-translation outputs. It accepts an Excel workbook with one segment per row, hides the original Translation 1 / Translation 2 identity during comparison by randomizing the left/right presentation per segment, and exports an XLSX with the original order restored and the requested `T2–T1` score.

The design was informed by the requested GPC workflow and by the human-evaluation emphasis of [HERMeS](https://aclanthology.org/2026.eamt-2.8/). The app does not require a database or command-line workflow for the reviewer.

## Input workbook

The first worksheet must contain these columns:

1. `ID`, a stable segment identifier.
2. `Source`, the source sentence.
3. `Translation 1`, the first translation.
4. `Translation 2`, the second translation.
5. `T2–T1`, initially blank or containing existing integer scores.

The app accepts the common hyphen variants `T2-T1` and `T2−T1` as well. IDs must be present and unique.

## Reviewer workflow

1. Upload the workbook in the sidebar.
2. Open segments in any order. Use **Open next unscored** for a quick pass, or choose an ID directly.
3. Read the blue source sentence and the two orange translation panels. The panels are called Translation A and Translation B because the original system identity is intentionally hidden.
4. Move the slider below the translations. Negative values favor the left panel, positive values favor the right panel, and zero records a tie. The app maps that choice back to `T2–T1` using the hidden per-segment order.
5. Reopen any segment to adjust its score. Slider changes are saved to Streamlit session state immediately.
6. Download the XLSX when finished. The file restores the genuine Translation 1 / Translation 2 order and colors the better translation cell green. Stronger preferences use the darker green; smaller preferences use the lighter green. Ties color both translation cells light peach.

Use **Download progress JSON** before closing a browser tab if you may need to resume later. Upload that JSON after uploading the same input workbook. Streamlit session state is intentionally per-browser-session and resets after a browser reload or a new session, so the progress file is the reliable handoff between sessions.

## Admin controls

The sidebar contains an **Admin settings** panel. Unlock it with the password configured as `GPC_ADMIN_PASSWORD`. An admin can choose 3, 5, 7, or 9 fixed slider points and customize the bold descriptions shown under the slider. The default five-point scale is:

| Value | Default description |
| ---: | --- |
| -2 | much better: left |
| -1 | better: left |
| 0 | same or identical |
| 1 | better: right |
| 2 | much better: right |

The output meaning remains `T2–T1`: negative means Translation 1 is better, zero is a tie, and positive means Translation 2 is better.

## Beginner deployment instructions for Streamlit Community Cloud

These steps use only the GitHub and Streamlit web interfaces.

### 1. Create a GitHub repository in the browser

1. Open [github.com](https://github.com/) and sign in as `YuriBalashov`.
2. Click the plus sign in the upper-right corner, then **New repository**.
3. Give the repository a short name, for example `gpc-streamlit`.
4. Choose **Private** if the translation data or application should not be public. Choose **Public** if you want anyone to be able to view the repository.
5. Select **Add a README file**, then click **Create repository**.

### 2. Add the application files through GitHub's web interface

For each file in this folder, use **Add file**, then **Upload files** in the new repository. Upload:

- `app.py`
- `gpc_core.py`
- `requirements.txt`
- `README.md`

Commit the files to the default branch, normally `main`. Do not upload `.streamlit/secrets.toml` or any file containing the admin password.

### 3. Connect GitHub to Streamlit Community Cloud

1. Open [share.streamlit.io](https://share.streamlit.io/) and sign in with the GitHub account connected to the repository.
2. If asked to authorize GitHub, approve the connection. Streamlit requires admin access to the GitHub repository in order to deploy it.
3. In the Streamlit workspace, click **Create app**.
4. Choose **Yup, I have an app**.

### 4. Choose the repository and entrypoint

Fill in:

- **Repository:** your GitHub username followed by the repository name, for example `YuriBalashov/gpc-streamlit`.
- **Branch:** `main`.
- **Main file path:** `app.py`.
- **App URL:** optional. Pick a memorable subdomain if it is available.

Click **Advanced settings** before deploying.

### 5. Set the admin password in Advanced settings

In the **Secrets** field, paste this TOML, replacing the value with a password you do not use elsewhere:

```toml
gpc_admin_password = "replace-with-a-long-random-password"
```

Click **Save**, then click **Deploy**. The application reads this secret as `GPC_ADMIN_PASSWORD` and does not store it in the repository.

### 6. Wait for the first deployment

Streamlit shows the deployment log. The first deployment may take a few minutes because it installs the packages listed in `requirements.txt`. When the app opens, upload `Input.xlsx` or another workbook with the required columns and test one or two segments.

### 7. Update the deployed app later

Edit or replace files through GitHub's web interface and commit the changes to `main`. Streamlit Community Cloud watches the connected repository and redeploys the app. Dependency changes in `requirements.txt` can take longer than ordinary code changes.

### 8. Open settings or change the password

From the Streamlit workspace, open the app's overflow menu and choose **Settings**. Use the **Secrets** tab to change `gpc_admin_password`. Use the **General** tab to change the app URL or access settings.

## Local development

If you later want to run the app locally, install the packages in `requirements.txt` and run:

```text
streamlit run app.py
```

The browser-based Community Cloud steps above do not require this local command.
