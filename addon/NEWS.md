# What is new in 1.6

**Update:** download `liminal-blender.zip` below and install it over the old version (Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk). Then restart Blender. Your scenes stay as they are; press *Generate* to get the new surfaces.

- **The VFX breakdown takes your shot apart.** Wherever you put a point, the film stops on that picture. First the camera leaves its place and shows only the rooms this shot sees, with the measured 3D body of the person standing in them. Ceiling and walls lift off and go back.
- **Then every real layer of that shot**: footage, camera track, cutout, plain rooms built up piece by piece, wireframe, materials, light and shadows, reflections, the measured shape, the person with their shadow, final picture. Each one can be switched off.
- **Clean changes between the layers.** A straight, thin line moves across, once from the left and once from the right. The torn bands and scraps are gone.
- **One button for all effects.** *Effects are on* switches post-processing and VHS off and on together. Off gives you an absolutely clean video. Your settings stay, and clean pictures lie in a folder of their own.
- **OpenEXR for compositing in other programs.** *Keep OpenEXR files* keeps every picture with its true colors and no effects, as the picture only or with all layers: depth, normals, light, reflections, materials and Cryptomatte. The panel shows how much space it needs before you start. With these files you can also change or switch off effects later without rendering again.
- **Cutout:** small loose bits floating beside somebody go away by themselves, and so does a photo or a guitar that is taken for a person for a blink. What sticks to somebody in a single picture goes, and what is missing in a single one comes back. Bits of the floor or the wall shut in between fingers, or between a hand and a face, are opened. *Calm the edges* does the same for finished cutouts.
- **1.6.1:** dark hair in front of an even, lighter wall comes out as single strands instead of a smooth block, without the colour of the wall in it. Gaps between the fingers of a hand open down to their shaded end, and the fingers keep their width. In front of a patterned wall or a poster, loose hair is still cut short, and between very fast fingers a dark haze can stay for a picture or two.
- **1.6.2:** closing Blender, or opening another file, now also ends the cutout and any other work in the background, and its folder can be deleted right away. Before, it worked on unseen and held on to its files. The X beside the progress bar stops such work at any time.
- **1.6.3:** nothing lies across the ceiling lamps any more. The rooms are built in blocks of 14.64 m. A lamp on the border of two blocks reaches a quarter of its length into the next one, and that block had kept its ceiling closed, between the plastic and the tubes. It now opens its ceiling for the lamp too. A lamp is also left out where a slanted wall would run through its corner. Rooms that are already in a scene change when you press the button that makes them again.
- **1.6.4:** the place of a clip can have keyframes, for small corrections where the measured camera movement and the rooms drift apart. Under *Move the shot* there are buttons to set, find and delete them. The camera, the people, their shadows, the sound and the VFX breakdown follow the correction. Generate keeps the keyframes and the rooms stay where they are. Another spot, moving the clip in the list and putting it at the 3D cursor take them along.
- **1.6.5:** the add-on finds the places where the phone lost its position and its track jumps from one picture to the next, and takes them out of every clip you import. Fast movement, stopping, knocks and putting the phone down stay as they were filmed. Clips that are already in a scene are only looked at: *Move the shot* lists the jumps, and one button takes them out or puts them back, with the people and their shadows. *Take out tracking jumps* in the film panel switches it off for new clips.
- **1.7.0:** hands, arms, legs and whoever comes into the picture shoulder first are now as far away as they really were, in every picture, so their shadows start right at the skin and no longer shake. The add-on finds the points of a hand and uses that a hand keeps its size, and that feet stand on the floor. When somebody comes into the picture, the very first corner of a shoulder or a hand is cut out as well. Hair in front of an even wall has far less wall left between the strands. **Show your clip** switches live between the rooms and what you filmed, with a slider to blend. **Fix the cutout by hand** opens a window in which you paint over holes, missed arms or bits of wall; it finds the real edge and carries it through the pictures around. Press *Get AI files* once for a small new model (4 MB), then *Cut me out* again. Outlines of your last cutout are kept, so most of the work is not done twice. **Checked so far:** the hard stretches of one clip (hands and arms, feet, the first and last pictures of somebody). **Not checked yet:** a whole clip from start to end with this version. A finger that swings in very fast can still come in one picture late.
- **1.7.1:** a black sock seen from above is no longer taken for a head. In a clip in which a face is seen only for a moment that made everybody's distance wrong.
- Breakdowns made with 1.5 are made again when you press the button.

**New in 1.5:**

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

