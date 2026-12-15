# MindRoom — Guesstimates & Thinking Games

A **₹0 / zero-cost** real-time multiplayer party game hub built to run **directly on GitHub Pages** (serverless WebRTC P2P via PeerJS) *and* optionally via a local Python server.

## 5 Games Included

1. **🎯 Fermi Showdown** — Wild numerical guesstimates (*"How many pairs of shoes are made every day?"*) with `K/Lakh/M/Crore/B` shortcuts, built-in **Fermi Scratchpad Calculator**, **Clue Tokens**, **⚡ 2x Confidence Lock**, and **🪙 Side-Betting** on anonymous sorted guesses!
2. **📐 Range Sniper** — Guess a `Min – Max` confidence interval. Tighter ranges earn massive points if the true answer falls inside.
3. **🃏 Mind-Read** — Game-theory & psychology traps (*2/3 of the Average*, *Lowest Unique Number*, *Don't Break the Pot*, *Highest Unique Bid*, *1.5x the Average*, *Minority Rule*).
4. **🔮 Poll Oracle** — Secretly vote Yes/No on spicy dilemmas and predict what `%` of your friends in the room said Yes!
5. **🧩 Brain Traps** — Classic cognitive illusions and paradoxes (Bat & Ball, Monty Hall, Birthday Paradox, Potato Paradox) where gut instinct lies.

Plus: **Custom / Inside-Joke Questions** right in the lobby, and a **Dark / Light Theme** toggle!

---

## Deploy Free on GitHub Pages (₹0 Forever)

Because the root folder contains `index.html`, `styles.css`, and `js/` (with `.nojekyll`), **GitHub Pages works out of the box with zero build tools**:

1. Create a new GitHub repo (e.g. `mindroom`) and push this folder:
   ```powershell
   git init
   git add .
   git commit -m "Initial MindRoom party games"
   git branch -M main
   git remote add origin https://github.com/<your-username>/mindroom.git
   git push -u origin main
   ```
2. On GitHub, open **Settings → Pages → Build and deployment**:
   - Source: **Deploy from a branch**
   - Branch: **`main`** / **`/ (root)`** → **Save**.
3. Open `https://<your-username>.github.io/mindroom/`, click **Create Room**, and share the invite link with friends anywhere!
   *(Note: In GitHub Pages P2P mode, keep the host's browser tab open while playing.)*

---

## Run Locally (Optional)

```powershell
python server.py
```
Then open `http://localhost:8000` (or double-click `play.bat`).

## Run Automated Tests

```powershell
python -m unittest discover -s tests -v
```
