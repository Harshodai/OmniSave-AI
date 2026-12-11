# OmniSave collector (Chrome extension)

Copies **your own** saved posts from LinkedIn, Medium, Substack, Instagram and X into a file on your computer.
It runs only when you click it, only in the tab you're looking at, and only with the permission to run
there (`activeTab` and `scripting`). It has no server and never sees your password: it reads your saved
list with the same requests the site's own page makes, from inside your signed-in tab.

## Install (developer mode, until it's on the Chrome Web Store)

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and pick this `extension` folder.
3. Pin **OmniSave collector** to the toolbar.

## Use

1. Open one of your saved lists, signed in:
   - LinkedIn: https://www.linkedin.com/my-items/saved-posts/
   - Medium: your reading list (https://medium.com/me/list/reading-list, then open the list)
   - Substack: https://substack.com/inbox/saved
   - Instagram: any instagram.com page
   - X: https://x.com/i/bookmarks, or your Likes page for likes
2. Click the OmniSave icon, then **Collect everything** the first time and **Collect new saves** after that.
   Keep the tab open until it says Done. It goes at about a page a second, like scrolling.
3. The file `omnisave-<site>-<date>.json` lands in Downloads. Run `omnisave import`, or ask Claude
   "import my new OmniSave saves" if you added the MCP server.

## Before you use it

Read each site's terms. Some, LinkedIn's among them, forbid browser add-ons that copy data from the site,
even your own. You use this at your own risk. Where a site offers an official data export, that is the
safer route.

`collect.js` here is a copy of `tools/omnisave/sync/collect.js`; a test keeps the two the same.
