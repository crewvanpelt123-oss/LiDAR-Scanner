# Installing LiDAR Scanner on your iPhone

This takes about an hour the first time, most of it waiting for Xcode to download.
After that, reinstalling takes about 30 seconds.

You need:

- Your Mac
- Your iPhone 16 Pro and a USB-C cable
- Your Apple ID (the free one is fine)

## 1. Install Xcode (once)

1. On the Mac, open the **App Store**, search for **Xcode**, and click **Get**. It is a large
   download (around 10 GB) and can take 30 to 60 minutes.
2. Open Xcode once. If it asks to install extra components, click **Install**. When it asks which
   platforms to download, make sure **iOS** is ticked.
3. In the menu bar, choose **Xcode > Settings > Accounts**. Click **+**, choose **Apple ID**, and
   sign in. You'll now see your name with "(Personal Team)" under it. Close the window.

## 2. Download the app's code (once, and again after each update)

1. Go to the LiDAR-Scanner repository on GitHub (signed in as yourself).
2. Click the green **Code** button, then **Download ZIP**.
3. Double-click the zip in Downloads to unzip it, drag the folder to your Desktop, and rename it
   **LiDAR-Scanner** (GitHub names it LiDAR-Scanner-main).

## 3. Get the iPhone ready (once)

1. Plug the iPhone into the Mac with the cable and unlock it. If the iPhone asks
   **Trust This Computer?**, tap **Trust** and enter your passcode.
2. Turn on Developer Mode: on the iPhone, open **Settings > Privacy & Security**, scroll to the
   bottom, tap **Developer Mode**, and turn it on. The iPhone restarts. After it restarts, tap
   **Turn On** when asked.
   - If you don't see Developer Mode, do step 4 below first (pressing Run makes it appear), then
     come back here.

## 4. Put the app on the iPhone

1. On the Mac, open **Desktop > LiDAR-Scanner > ios** and double-click
   **LiDARScanner.xcodeproj**. Xcode opens.
2. In the left sidebar, click the blue **LiDARScanner** icon at the very top.
3. In the middle, under **TARGETS**, click **LiDARScanner**, then click the **Signing & Capabilities** tab.
4. Next to **Team**, choose **your name (Personal Team)**. Leave everything else as it is.
5. At the top of the Xcode window, in the middle, click the device menu (it may say
   "Any iOS Device") and choose **your iPhone**.
6. Press the **Run** button (the ▶ triangle at the top left), or press **Command-R**.
   The first build takes a minute or two.
7. The first time only, the iPhone says the developer is not trusted. On the iPhone, open
   **Settings > General > VPN & Device Management**, tap your Apple ID under Developer App,
   and tap **Trust**. Then press **Run** in Xcode again.

The app opens on the iPhone. When it asks to use the camera, tap **Allow**.

## 5. Every 7 days

With a free Apple account, the app stops opening after 7 days. Your scans are still there.
To fix it: plug in the iPhone, open **LiDARScanner.xcodeproj**, and press **Run**.

## 6. Check the compass once

1. Open Apple's **Compass** app, hold the phone upright as if taking a photo, and note the heading.
2. Open LiDAR Scanner, start a building, and tap **Scan rooms on the first floor**. Hold the phone
   the same way, facing the same direction.
3. The compass badge in the top right should read within about 10 degrees of the Compass app.
   If it says something very different (for example east when Compass says west), tell me and
   I'll fix it before you scan for real.

If the badge says **Wave phone in a figure 8**, do that for a few seconds to calibrate it.

## 7. Scan and convert

On the iPhone:

1. Tap **+**, enter the site name, the building and the number of floors. Leave **Test site** on
   for your house.
2. Tap **Scan rooms on the first floor**, then **Scan a room**. Walk slowly along the walls, then
   tap **Done with this room**.
3. Type the room number, pick the type, and set each door's toggles. The orange numbers on the
   sketch match the door list. Tap **Save**. If the scan looks wrong, tap **Rescan**.
4. Repeat for each room. Scan hallways in pieces of 30 to 40 ft that overlap a little.
   **Scan a whole floor without leaving the scan screen.** Rooms scanned in one visit line up
   with each other; a room from a later visit has to be dragged into place in the editor.
5. Tag each stairwell as **Stairwell**. On a second floor, use **Link a stairwell between
   floors** so the Mac can stack the floors.
6. Tap **Send to Mac** and AirDrop the zip to your Mac. It lands in **Downloads**.

On the Mac, open **Terminal** (press Command-Space, type Terminal, press Return) and run:

```sh
cd ~/Desktop/LiDAR-Scanner/mac
python3 convert.py ~/Downloads/Test-House.lidarscan.zip
```

Use your zip's real name. Tip: type `python3 convert.py ` (with a space), then drag the zip from
Finder into the Terminal window to fill in its name.

Pick the `.campus.json` file when importing, not the folder your Mac unzipped next to it.
It writes a `.campus.json` next to the zip and lists anything still to fix. Open Kairos as usual
(`python3 tools/run_simulations.py` or `python3 tools/serve_viewer.py`), go to **Edit plan**, and
click **Import campus JSON**.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "Failed to register bundle identifier" | In Signing & Capabilities, change **Bundle Identifier** to something unique, such as `com.yourname.lidarscanner`, and press Run again |
| "Developer Mode disabled" | Do step 3.2 above |
| "Could not launch… untrusted developer" | Do step 4.7 above |
| Xcode says the iPhone is "preparing" or "busy" | Wait a few minutes with the iPhone unlocked and plugged in |
| Build fails with a red error | Take a screenshot of the error and send it to me |
| The app won't open after a week | Step 5 |

A free Apple account can have up to 3 of your own apps on the phone at once.
