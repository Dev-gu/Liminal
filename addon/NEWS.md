# What is new in 1.5

**Update:** download `liminal-blender.zip` below and install it over the old version (Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk). Then restart Blender. Your scenes stay as they are; press *Generate* to get the new surfaces.

- **A new VFX breakdown.** Pick the points where the film stops: a click adds one, another takes it away, and in the timeline you can drag them. At each point the picture goes back to the footage and through every stage, then the film goes on. Sound stops and starts with it.
- **A flight over your rooms** in the breakdown, on by default. The camera rises out of its place, ceiling panels and the walls in the way lift off one after the other, the view turns slowly over black, and everything goes back together on the way in.
- **Calmer cutouts.** Every new cutout now ends with a pass that takes flicker off the edges and closes holes in a cheek beside a hand. For a cutout that is finished already, press *Calm the edges*: nothing is cut out again, and *Go on* renders only the pictures that changed.
- **1.5.3:** calming the edges of a cutout no longer bites into somebody whose shadow has the colour of the wall behind, and it leaves dark hair on a dark wall alone. It now only trusts a colour when inside and outside look clearly different.
- **1.5.2:** ceiling and walls lift off and come back smoothly from the first picture of the flight to the last. Before, they jumped half open. Flights made with 1.5.0 or 1.5.1 are rendered again when you press the button.
- **1.5.1:** in the flight, narrow strips of wall go and come back with the wall they belong to, and no scraps are left hanging in the air.
- **Breaking walls open is about twice as fast** in big volumes. The holes look exactly the same.
- **Loose ceiling tiles.** Here and there a tile is pushed up, turned or tilted a little. The slider is under *What gets generated*.
- **Faster render settings by default.** 64 rays a pixel with a new pattern of noise in every picture. In tests they looked as clean as 128 and took a little more than half the time.
- **Contrast and highlights** in the post-processing: shadows a little deeper, lit walls a little brighter. On in new scenes. Scenes you have already keep their look.
- Rails and hangers above the ceiling now sit where the seams between the tiles are.

**New in 1.4.2:**

- **Fixed: a click could take a person with it.** Clicking a dark thing away could also take somebody out in another part of the clip, where they were just as dark. Now the size and the place in the room have to fit as well, and when in doubt nothing more is taken.
- **Put back works for each part of the clip on its own.** Bring back one stretch of pictures and leave the rest out. Did an older version take somebody out? Put that stretch back.

**New in 1.4.1:**

- **Click a wrong piece away.** Was a photo on the wall or a piece of furniture taken for a person? Press *Click a wrong piece away* under *Cut me out* and click it. It goes away in the whole clip, with its shadow. You stay, and nothing is cut out again. *Put back* brings it back.

**New in 1.4:**

- **Break walls, floors and ceilings open.** Put a shape where you click and everything it touches is torn open, with torn paper, broken board and rubble. Move, turn or stretch it and the hole follows. Any closed mesh works as a shape.
- **A real building behind every surface.** Studs, insulation, pipes and cables in the walls, joists and floorboards under the floors, round metal ducts, pipes on hangers and steel beams above the ceiling. What nobody can see is not rendered.
- **Cleaner cutouts.** A third free model tells people from furniture, gaps and thin breaks in somebody are closed, most photos on the wall are left out, and edges stay still where nothing moves. Press *Get AI files* once more after the update (1.3 GB). Very fast hands and feet can still show small faults. The new cutout ran through whole clips by itself; a complete run started from inside Blender was not finished before this release.
- **Lamps with real light inside.** Tubes and bulbs shine through the plastic, glass or cloth around them, so light and shadows have depth.
- **Better surfaces.** New concrete, wood, plaster and torn paper, fainter stains with their own slider, and small unevenness where walls meet the floor.
- **Post-processing** on every render: a soft glow, a light lens look and darker corners. Every part has a switch and sliders.
- **VHS effect**, optional: a light old tape look over the finished picture, with all settings of ntsc-rs. It can be changed or taken off later without rendering again.
- **Your voice sounds like the room you are in.** Small rooms answer short, big ones long, and it changes while you walk.

