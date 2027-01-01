# What is new in 1.9

![Liminal](https://raw.githubusercontent.com/Dev-gu/Liminal/main/addon/guide/cover.jpg)

**Update:** download `liminal-blender.zip` below and install it over the old version (Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk). Then restart Blender. Your scenes and their rooms stay exactly as they are.

- **New yellow rooms.** New volumes start with *Open and calm*: wide, nearly empty rooms, low walls with a wooden cap, papered piers and broad ways from one room into the next. The wallpaper is paler, the carpet smoother, the light softer. Scenes you already have keep *As before*, and the same number still gives the same place there.
- **Lore accurate.** The first choice under *What gets generated*, *Rooms*: much more yellow, big bright halls with rows of pillars, solid blocks, walls that just end, very large ceiling tiles, and only the kinds of room the found recordings show. Most rooms are empty, or hold one single thing.

![A hall from Lore accurate](https://raw.githubusercontent.com/Dev-gu/Liminal/main/addon/guide/hall.jpg)

- **Ceiling tiles in three sizes:** 61 x 122 cm, 61 x 61 cm and 127 x 114 cm. Lamps and loose tiles take the size of the tiles.

![61 x 61, 61 x 122 and 127 x 114 cm](https://raw.githubusercontent.com/Dev-gu/Liminal/main/addon/guide/tiles.jpg)

- **Your own character as a stand-in.** *Wears*, *My own* opens a .blend, .fbx or .glb file with a rig, or takes one from the scene. Bones are found by themselves, for rigs named like Mixamo, Rigify, Unreal, VRM and others. Your character walks, holds the camera and stands in mirrors, with its own materials and hair, and its own file stays untouched.
- **Play the film onto a stand-in.** With *Play onto a stand-in* in the cutout panel nobody is cut out. The add-on follows whoever is in the film, and a stand-in does in the rooms what they did: every step, every hand.
- **Turned to myself.** When you turn the camera round in your hand, whoever films holds it out with one arm and lets the other one hang, as people do in a vlog. Turning back, or turning round with the whole body, is told apart by itself.

![Filming ahead, turned round, and what the camera sees](https://raw.githubusercontent.com/Dev-gu/Liminal/main/addon/guide/vlog.jpg)

- **Faster.** Cutting people out took about half the time in our test clip (218 instead of 430 seconds), with every picture the same. Outlines from older versions are followed anew once.
- **Hair in mirrors** was see-through for whoever films. It is solid now.
- The **tree** is gone. Potted plants stay.

# What was new before

**New in 1.6 to 1.8:**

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
- **1.7.2:** a long clip with **Cutout detail** on Best needed more than 50 GB of memory and stopped halfway. The big pictures now lie in a file in the clip's cutout folder while it works, which goes away by itself (a 48 second clip at 60 pictures a second needs about 60 GB free on the disk, and it says so at the start if there is not enough). Following people is also saved along the way: if a cutout is stopped, by whatever it is, press **Cut me out** again and it goes on after the last finished step. On Best, the second model that follows people now works at 960 lines on graphics cards with less than 20 GB, because above that the card was too full: in a test of 100 pictures this step went from 26 minutes to under two, with differences only in single hairs. Outlines from before this version are followed anew once.
- **1.7.3:** your own leg, filmed from above, could be taken for an arm on Best. Then its distance was wrong and the foot lay under the floor. The add-on now also goes by how far the phone looks down.
- **1.7.4:** **Keep in front of the walls**, a button in the box of every person. Where somebody was filmed farther away than the next wall of the rooms, they reached into the wall and it covered them. Choose the pictures, and the add-on brings them out in front of the wall there. They keep their size in the picture, and other pictures stay as they are.
- **1.7.5:** the **VFX breakdown** could get stuck when Blender turned down one of its many renders, and then its copies of the rooms stayed in the scene: every wall, floor and ceiling was there twice. It now notices and tries again, and everything is put back also after an undo, when you stop it, or when a file was saved in the middle and is opened again. **VHS effect:** the strip at the bottom now goes over the whole width, also over people in dark clothes, where it was missing before (*Strip over everything*). Pictures with the VHS effect are made again the next time, without rendering.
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
- **1.8.0: people.** Whoever films has a shadow now. While nobody is cut out of the clip, somebody walks behind the camera whom the camera does not see. Without a cutout it is a whole person holding a camcorder or a phone, and a mirror shows them filming. In a film with a cutout it has no arms, and it fades away while somebody is in the picture. And if you like, **a figure walks through the rooms**, ahead of the camera or along a line you draw. Steps are worked out one by one, so feet stand on the real floor, also on stairs, and the movements come from measured walks of real people, in six manners. **Make your own person:** gender, age, height, weight, build, face, skin, eyes, hair, beard, and a protective suit or sweater, pants and sneakers in any color. *Somebody else* rolls the dice. **One press for everything:** *Render video* makes the film, the VHS effect, the breakdown and the joined video by itself. **Fixed: VHS on one picture only.** When Blender wrote the video itself, only the last picture got the effect. Now every picture has it. **Breakdown:** it stays clean of VHS, wireframe is off unless you want it, and the light and shadow stages show the shadows of people without the people. **Cutout:** somebody who bends over is recognised by their sideways face, and keeps their whole shadow. **A new menu:** five headings (Rooms, Clip, Stand-ins, Light & sound, Render) instead of one long list, with everything that is rarely needed folded away. **More to set:** colors of walls, floors and ceilings, wallpaper lines, carpet marks, relief, and six ready looks; your own are kept under a name. **Closer to the movie:** paler wallpaper with a soft print, fine lines and rolls, carpet with brushed pile, finer ceiling seams. Loose ceiling tiles stay in their frame instead of standing up. Press *Generate* to get the new surfaces.
