# How to use Liminal for Blender

From a clip filmed with a phone to a finished video of you in the Backrooms, with one button. Everything can also be done step by step, and every room can be changed by hand.

**Contents:** [What you need](#what-you-need) · [Install](#install) · [First video](#your-first-video) · [Step by step](#step-by-step) · [Rooms from your walk](#rooms-from-your-walk) · [Several clips](#several-clips-in-one-film) · [Rooms and light](#rooms-objects-and-light) · [Breaking walls open](#breaking-walls-floors-and-ceilings-open) · [Moving the shot](#moving-the-shot) · [Flashlight](#flashlight) · [Sound](#sound) · [Post-processing](#post-processing) · [VHS effect](#vhs-effect) · [Clean video and OpenEXR](#clean-video-and-openexr) · [VFX breakdown](#vfx-breakdown) · [Filming tips](#filming-tips) · [When something goes wrong](#when-something-goes-wrong) · [Licences](#licences)

## What you need

- Blender 5.0 or newer, also from Steam.
- Windows and an NVIDIA graphics card with 12 GB of memory for cutting people out. Rooms alone work on any computer that runs Blender.
- 15 GB of free disk space for the AI files.
- The CamTrack AR app on your phone. It records the video together with the movement of the phone.

## Install

1. Download `liminal-blender.zip` from the [latest release](https://github.com/Dev-gu/Liminal/releases/latest). Do not unzip it.
2. In Blender choose Edit, Preferences, Get Extensions. Click the arrow at the top right, then Install from Disk, and pick the zip.
3. Move the mouse over the 3D view and press **N**. Open the tab **Liminal**.
4. If you see *Get helper programs*, press it. It fetches Node.js, which runs the generator of the rooms.
5. Press *Get AI files* once. They are 8.7 GB and are kept in the folder `LiminalAI` in your user folder. You only need them for cutting people out. After an update of the add-on the button can come back; then it fetches only what is new.

## The menu

Five headings at the top of the tab, in the order you work. Only the panels of one heading are shown at a time.

![The five headings of the menu](guide/menu.jpg)

- **Rooms:** make them, change their look, set up single floors and rooms, break holes, look inside.
- **Clip:** your filmed clip, the cutout, and where the shot stands in the rooms.
- **Stand-ins:** the shadow of whoever films, and a figure that walks.
- **Light & sound:** exposure, flashlight, sound.
- **Render:** the film, post-processing, the VHS effect and the VFX breakdown.

What you rarely need is folded away: click a small arrow to open it. While something runs in the background, its bar is right under the headings, whichever one you are in.

## Your first video

1. Film with CamTrack AR and export the clip. The app makes a zip. Copy it to your computer and leave it zipped.
2. Choose the kind of rooms in the list **Rooms**. *Classic Backrooms (yellow)* is the default.
3. Drag the zip into the 3D view, or press **Clip to finished video** and pick it.
4. Wait. The add-on builds the rooms, finds a place where your whole walk fits, cuts everybody out, makes the sound, sets the brightness and renders.

The video is in a new folder beside the zip, called like the clip with *Backrooms* behind it.

Blender opens its own render window. If it is closed by accident, the render goes on after three seconds. To really stop, switch off *Go on if it is stopped* first. *Go on* picks up where it stopped.

## Step by step

The buttons are under **Clip**, in *Import settings and single steps*; rendering is under **Render**.

| Button | What it does |
| --- | --- |
| Import CamTrack clip | Brings in the camera with its lens and frame rate |
| Use the tracked camera | For a shot you tracked with Blender or any other tracker. It takes over the scene's camera, with the clip behind it, the picture it starts at and the bend of its lens. Your frame range, frame rate, size and motion blur stay. Set *Floor height* first, if your floor is not at 0 |
| Another spot | Looks for another place in the rooms where the walk fits |
| Cut me out | Cuts out everybody in the clip, also when only a hand is in the picture |
| Click a wrong piece away | Takes out a thing that was taken for a person. See below |
| Fix the cutout by hand | Opens a window in which you paint over holes and missed parts, see below |
| Calm the edges | For cutouts made with an older version: takes flicker off the edges and closes small holes. Nothing is cut out again, and *Go on* renders only the pictures that changed. New cutouts have it already |
| Make the sound | Hum of the lamps, air, echo and the sound of your clip |
| Set brightness | Sets the exposure to the rooms you are in |
| Render video | Renders and joins the pictures and the sound |
| Look through the clip's camera | Shows the shot in the 3D view |

Settings worth knowing:

- **Camera only, no people** takes just the camera movement. Nobody is cut out. The sound of your clip stays in the video. Set *Sound of the clip* to 0 if you do not want it.
- **With or without people, for each clip.** In a film with several clips, the little person beside each clip in the list switches its cutout on or off. Off, only the camera of that clip is used, and a cutout that is there already is hidden, not deleted. *Cut out new clips, too* decides whether clips you add are searched for people at all.
- **Pictures a second** set to 30 halves the render time of a clip filmed with 60.
- **Render quality** is the number of rays for each pixel. 64 is clean: next to 128 there is no difference to see, and it takes little more than half the time. Try 32 for a test.
- **Cutout detail**, **Sharpen** and **Even out light** need another press on *Cut me out*.
- If you cut a clip out again after the video was rendered, press *Go on*. Only the pictures in which something changed are rendered again. The old ones are kept in the folder `pictures before`.
- Every person has their own box with *Lit by the room*, *Brightness*, *Nearer or farther* and a button that hides them.
- *Keep in front of the walls* in the same box helps where a wall of the rooms covers somebody for a while. Give the first and the last picture; only these change, with a soft start and end over a few pictures. Then render these pictures again.

Shadows need no setting. The add-on follows head, arms, hands, legs and feet of everybody and lets a body in the same pose throw the shadow, also where the picture cuts somebody off.

### Click a wrong piece away

Sometimes a photo on the wall or a piece of furniture is taken for a person.

1. Go to a picture of the clip that shows it.
2. Press **Click a wrong piece away** and click right on it. Right click or Esc stops without changing anything.
3. Wait until the bar at the top of the panel is done. That can take a minute in a long clip.

It goes away in the whole clip, with its shadow. You stay as you are, also where you pass in front of it, and nothing is cut out again. If slivers of it are left, click those too.

- **Put back**, under the button, brings a piece back. Every stretch of the clip has its own line, so one part can come back alone. Ctrl+Z does not work for this.
- The same thing at another time of the clip goes too, but only when it is surely the same. If it is still there, click it there as well.
- Do not use Blender's own Delete key for this: the thing is often in the same object as you, and you would go with it.
- If part of the video is rendered already, **Go on** renders only the pictures that changed.
- Pressing *Cut me out* again with other settings makes a new cutout, and wrong pieces have to be clicked away again.

### Fix holes and missed parts by hand

For what the cutout still gets wrong: a hole, an arm that was missed, a picture in which you were not found at all, or a bit of wall that came along.

![The menu of the window for fixing by hand](guide/fix-by-hand.jpg)

1. Press **Fix the cutout by hand**. A window of its own opens with your clip. Everything that is not cut out is tinted pink, so holes are easy to see.
2. **Next doubt** jumps to places worth a look: where somebody appears or is suddenly gone, and where the cutout jumps in size. The arrow keys go picture by picture.
3. Paint over what is missing with the left mouse button. The right mouse button takes something out. Paint loosely: the real edge is found inside of your stroke.
4. Press **Put it into the cutout**, or Enter. What you painted in one picture is followed through the pictures before and after it, and stops where the cutout is right again.

- **Follow it for** says how many pictures it goes at most. 0 changes only the picture you see.
- Between fine hairs the brush takes out exactly what you paint, so make it small there.
- **Take the last one back** undoes it in all its pictures.
- If you press *Cut me out* again later, **Do my old fixes again** paints the same into the new cutout.
- *Go on* renders only the pictures that changed.

## Rooms from your walk

Switch on **Rooms from your walk** and the rooms are built around the way you walked:

- A hall where you went straight on, a room where you turned or stood around.
- A wall where you put the phone down at one. The add-on finds that wall when it cuts you out.
- No wall, column or furniture in your way.

*Another spot* builds other rooms around the same walk. Move the shot by hand and press *Generate*, and the rooms follow it. Everything else can be changed as usual, for one room or for all.

![Rooms built around a walk. The red line is the walk, drawn in for this picture](guide/walk.jpg)

## Several clips in one film

1. Import the first clip.
2. Press **Add the next clip**. It comes after the first one as a hard cut and starts where the first one ended, looking the same way.
3. To start somewhere else, click the clip in the list and use *Move*, *Turn* or *Start at 3D cursor* in the panel **Place in the rooms**.

The arrows change the order and the cross takes a clip out. If the phone was put down at a wall in the clip, the add-on looks for a wall like it in the rooms, and that counts more than starting where the last clip ended. You can also pick or drop several zips at once.

## Rooms, objects and light

1. Press **New volume** and stretch the box. A taller box gets more floors. *Use mesh* takes any closed mesh as the box.
2. Press **Generate**. *Somewhere else* builds another part of the endless place.

- **Look**, **Floors** and **Single rooms** have sliders for light, colour, dirt, how forgotten a place is, and how many objects there are.
- **Hide roof** and **Hide walls** open a floor or a room so that you can look in. They can be hidden in the render as well.
- **What gets generated** decides on the style, lamps, stairs, pits, bent rooms and more. Press *Generate* afterwards. *Loose ceiling tiles* sets in how many rooms a few tiles lie a little loose in their frame; 0 leaves the ceiling perfect.
- **Walls, floors and ceilings**, folded into *Look*, colors each of the three and sets how strong the wallpaper's print and fine lines, the marks in the carpet and the relief of all surfaces are.
- **Old yellow light**, folded into *Look*, *Lamps*, gives the yellow rooms the light of old tubes: greenish yellow where it is bright, warm brown in the shade. New volumes have it. Other styles do not change.
- **Ready looks:** the small button in the head of *Look* lists them, such as *Freshly built* or *Long forgotten*. Type a name and press + to keep your own, for other projects too.
- **Rooms of your own** puts a room of a certain size, shape and style where you want it.
- Click an object to swap it for another, or to add one. What you moved by hand stays when you press *Generate* again, as long as *keep* is on.
- **Stain strength** in *Look*, *Walls, floors and ceilings*, makes all stains fainter or stronger.
- **Flicker** writes the flickering of the lamps as animation.

### Which rooms you get

*Rooms*, under **What gets generated**, decides how the place is built. Press *Generate* after a change. Every new volume starts by chance with one of the first two, each with its own ceiling tiles and light; the line at the bottom of Blender says which.

- **Lore accurate** keeps to what the found recordings show: much more yellow, big bright halls with rows of pillars, solid blocks, walls that just end, and mostly empty rooms with one single thing in them. It also sets the very large ceiling tiles.
- **Open and calm** gives wide, nearly empty rooms of one height with low walls and papered piers.
- **As before** builds every kind of room, as the add-on did up to version 1.8. Scenes from before keep it.

![A hall from Lore accurate](guide/hall.jpg)

![Open and calm](guide/yellow.jpg)

*Ceiling tiles* has three sizes: 61 x 61 cm, 61 x 122 cm and 127 x 114 cm. Lamps fit the tiles.

![61 x 61, 61 x 122 and 127 x 114 cm](guide/tiles.jpg)

![Two floors with the roof hidden](guide/rooms.jpg)

## Breaking walls, floors and ceilings open

Behind every surface is what a real building has there: studs, insulation, pipes and cables in the walls, joists and boards under the floors, round metal ducts, pipes on hangers, cables and steel beams over the ceiling. It is left out of the render as long as nobody can see it.

1. In the panel **Break holes** choose a *Shape* and its size, press **Break open** and click a wall, a floor or a ceiling.
2. Move, turn and stretch the shape like any other object. The hole follows. The shape itself is never rendered.
3. Set how it breaks: *Noise* makes the outline wilder, *Piece size* the bits that broke out, *Torn paper* and *Paper strips* the wallpaper round it, *Rubble* what lies on the floor below. *Break studs too* goes through the timber, *All the way through* into the next room. One shape opens every wall, floor and ceiling it touches, so a single big one can tear through all of them; lift it off the floor if the floor should stay whole.

**Use selected as break shape** takes any closed mesh of your own. *Close the hole* mends it again. *Take off*, under **Look inside**, removes a whole floor or ceiling.

![A break shape in a wall and its settings](guide/break.jpg)

![Left: ducts, pipes and beams above a broken ceiling. Right: one big shape through a wall, the ceiling and the floor](guide/behind.jpg)

## Moving the shot

The camera, the people and their shadows move as one. *Move* and *Turn* work with the mouse, *Start at 3D cursor* puts the start where you clicked. **Add selected** puts your own character, light or shadow catcher into the same group.

### Seeing your clip while you line things up

**Show your clip**, under *Clip* and *Place in the rooms*, puts what you filmed in front of the rooms while you look through the camera, always at the same picture. **Rooms to clip** blends between the two. It is live in the 3D view, also in solid view, and you can move everything meanwhile. A render never shows it.

A hand is as far away as it really was. If it should go through a wall, move the shot close enough that the hand reaches the wall.

### Lining the shot up over time

Sometimes the phone loses its place for a moment, and its track jumps from one picture to the next. New clips have such jumps taken out by themselves. For a clip that is in the scene already, **Place in the rooms** lists them: press *Take out tracking jumps*, and press it again to put them back. Keyframes you have set stay as they are, so delete those that only made up for a jump.

What is still off after that, you put right with keyframes on the place of the clip:

1. Go to the last picture where everything still fits. Under **Place in the rooms** press *Set keyframe here*.
2. Go to the picture where it is off. Move the shot with **G** or turn it with **R** until it fits. Press *Set keyframe here* again. In between it glides from one to the other. For a sudden jump, set the two keyframes right before and right after it.
3. Do the same wherever it drifts again. The arrows beside the button go from keyframe to keyframe.

If the panel says *Not kept yet*, you have moved the shot without setting a keyframe, and the next picture would undo it. *Move all keyframes along* uses that move for the whole clip instead. The rooms stay as they are, also when you press *Generate*.

## Stand-ins

**Whoever films** is on by itself. Somebody stands behind the camera and walks, turns and crouches with it. The camera does not see them, only their shadow, when a lamp is behind you.

- Without a cutout it is a whole person who holds a camcorder or a phone with both hands. A mirror shows them too, filming. Switch *Seen in mirrors* off if you want only the shadow.
- In a film with a cutout it has legs, a body and a head but no arms, since yours are in the clip. It is in no mirror, and it fades away while somebody is in the picture.
- *Height* and *Camera to body* fit it to you. Untick the box in the panel's head if you want no shadow.

**Walking figure** is somebody everybody sees.

- *Ahead of the camera* walks the way your camera takes, always the same bit in front of it.
- *Along a line* follows a line on the floor. Move its points, or add more in edit mode. Speed, when they set off and what happens at the end can be set.
- *Walks* is the way somebody moves: calm, slow, brisk, careful, tired or relaxed.

**Who they are** is up to you, for both of them. *Clothes* is the protective suit or sweater, pants and sneakers, each with its own color. In *Body*, *Face and skin* and *Hair* you set gender, age, height, weight, muscles, shoulders, chest, waist and hips, the face, eyes and skin, nine ways to wear hair, its length and color, eyebrows and a beard. **Somebody else** rolls the dice. *The same* gives one of the two the looks of the other.

![Different people made with the sliders](guide/figures.jpg)

![Whoever films, seen in a mirror](guide/mirror.jpg)

### Your own character

1. Under *Wears* choose **My own**.
2. Press the button to open a .blend, .fbx or .glb file, or pick the rig in *Character* if it is in the scene already.

Any rig in the shape of a person works. Its bones are found by their names, or by how they hang together. Meshes, materials and hair come along, and its own rig is not changed. *Height* makes it as tall as you want. Both whoever films and the walking figure can wear it.

### Turning the camera to yourself

When you turn the camera round in your hand, whoever films holds it out with one arm and lets the other arm hang. The camera sees them then. When you turn round with your whole body, both hands stay on the camera. *Turned to myself* can also be set to *Always* or *Never*.

![Filming ahead, turned round, and what the camera sees](guide/vlog.jpg)

### A stand-in until you are in the picture

Your clip shows you only when the camera is turned to you. Before and after that nobody is there, not even your feet when the camera looks down. Switch on **Seen where nobody is cut out** in *Whoever films*, and a whole stand-in is there in those pictures, under the camera and holding it. As soon as somebody is cut out the stand-in is gone, so nobody is there twice. Choose with *Wears* who it is: the suit, everyday clothes, or a character of your own that looks like you. Clips without a cutout have the stand-in all the time.

### A stand-in that does what you did

Switch on **Play onto a stand-in** in the cutout panel. Nobody is cut out any more. Whoever is seen in the film is followed, and a stand-in does in the rooms what they did. *Stand-in* says which one: whoever films, for films of yourself, or the walking figure. The clip has to have been cut out once, because that is how the add-on knows where arms and legs are. Switch it off and the cutout is back.

Feet find the floor by themselves, also on stairs. After *Generate*, or when you move the shot, the steps are worked out anew. Another number under *Movement* gives other small movements.

## Flashlight

**Add flashlight** gives the camera a beam. The flashlight itself is never seen. *Pull up* and *Put down* animate it from the picture shown now, and *Up* can be keyed by hand.

## Sound

The hum comes from where the lamps hang and moves as you turn. Your voice sounds like the room you are in: the add-on follows the sound from wall to wall, so a small room answers short and close, a big one long, carpet dull and tiles hard. It changes while you walk from one room into the next. The panel **Sound** has sliders for hum, air, echo and the sound of the clip. After moving a shot the sound is made anew when you render.

## Post-processing

Every render gets a light finish by itself: lamps glow a little, contrast and highlights are lifted slightly in new scenes, the picture bends and gets thin color edges like through a lens, it is a touch softer, and the corners are darker. Nothing needs to be set.

- The box in the head of the panel **Post-processing** switches it off and on.
- Glow, lens, softness and dark corners each have their own switch and sliders. The button at the bottom brings the first values back.
- It is made with nodes in Blender's compositor. If you have nodes of your own there, they stay, and this comes after them.

![The same picture plain, with post-processing, and with the VHS effect on top](guide/look.jpg)

## VHS effect

Off at first. Tick the box in the head of the panel **VHS effect** and everything looks as if it came from an old tape, very lightly, people included. All settings of ntsc-rs are there.

- *Show on the last render* tries it on the picture you see in the render window.
- The plain pictures are kept, the ones with the effect lie in a folder beside them. So you can change it or switch it off later and press *Make the video again from its pictures*. Nothing is rendered twice.
- A tape has a thin dark line at the left edge and some flicker at the very bottom. *Clean side edges* takes the line away. *Strip over everything* lets the strip at the bottom run over the whole width, also over people in dark clothes.
- It is on every picture of the video, also when you render with Blender's own command instead of the button.
- It works on Windows.

## Clean video and OpenEXR

**Effects are on** under *Render* is one button for everything together: post-processing and VHS. Press it and the video comes out absolutely clean, straight from the renderer. Press it again and all your settings are back. Videos and pictures without effects get their own names and their own folder (`pictures clean`), so neither ever replaces the other.

**Keep OpenEXR files** is for compositing in other programs. Every picture is also kept in the folder `OpenEXR`, with the true colors and brightness from the renderer and no effects.

- With these files you can switch effects off and on, or change them, without rendering again. Press *Make the video again from its pictures*.
- **What is in them:** *Picture only*, or *All layers*: also depth, normals, light, reflections and materials on their own, and Cryptomatte, with which you can pick out every person and thing.
- **File size:** *Full quality* loses nothing. *Small* loses a little that nobody sees.
- The panel shows how much space the whole film will need and how much is free. If it does not fit, nothing is started. *All layers* is more than ten times as large as the picture alone.
- The colors are linear with Rec.709 primaries. A small text file in the folder says how to set the other program so that it looks like the video.
- A film that is rendered already has no OpenEXR files. Switch it on and press *Go on* to render them; your finished pictures stay until the new ones replace them.

## VFX breakdown

A video that shows how a shot was made. Wherever you put a point, the film stops on that very picture and this shot is taken apart: the camera leaves its place and shows the rooms of the shot from outside, ceiling and walls lift off and go back. Then it goes back to your footage and through every layer of the shot until the finished picture stands there again, and the film goes on.

The stages at a point, in this order:

1. The flight: the rooms this shot sees, on black, with the measured 3D body of the person standing where they stood and thin lines for the camera.
2. Footage, camera track and cutout.
3. Plain rooms, built up piece by piece: floor, walls, ceiling, things.
4. Materials without light, light and shadows, reflections, lit rooms. These are the real passes of the render. Shadows that people and stand-ins throw are in them, the people themselves are not. *Wireframe* can be switched on as well.
5. The measured shape of the person, the person with their shadow in the rooms, and the final picture.

![The flight over the rooms: ceiling and near walls are gone, thin lines show where the camera was](guide/flight.jpg)

**Pick the points.** Go to a picture in the timeline and press **Stop here**. Every point is a marker called *Breakdown*: drag it in the timeline, click it in the list to go there, take it away with the X. **Pick good ones** looks for calm pictures with somebody in them. If there are no points when you start, this happens by itself. Add as many as you like, also after rendering: what is there already is used again.

**The flight** (on). The camera rises out of its place and looks at the rooms from above, on black. Ceiling panels and the walls in the way lift off one after the other, the view turns slowly, and everything goes back to its place on the way in. **Seconds for the flight** and **Turn** change it. The stages need only a few pictures each, but the flight has to be rendered: ten seconds at 30 pictures a second are 300 pictures for each point. The panel says how many it will be. Switch **Fly out over the rooms** off if you only want the stages.

- Finished pictures of your film are used. Only what is missing is rendered, and the film itself is not changed.
- The sound of the film stops and goes on together with the picture.
- Switch off stages you do not want. The footage and the camera track show the place where you filmed.
- **Mask moves** picks the way it goes. **Seconds for each stage** and **Of that the mask moves** set the speed.
- **Keeps playing** is the other kind of breakdown: the stages change while the film goes on, without points and without the flight.
- **Film and breakdown in one video** also makes one file with the whole film first and the breakdown after it.
- **Breakdown with every film** (on) does all of it with one press: *Render video* makes the film, then the breakdown, then the joined video.
- The breakdown stays clean when the VHS effect is on. *VHS on the breakdown* puts it there too.

![Cutout, gray rooms, light coming in, final picture](guide/vfx.jpg)

## Filming tips

- Good, even light and clothes that stand out from the background give the cleanest edges.
- Keep hands and arms at least 20 cm from the lens.
- Walk calmly. Very fast turns smear the picture, and what is smeared is hard to cut out.
- Start with the floor and some furniture in the picture, so that the app finds its bearings.
- Leave a little time before and after what you want to show.

## When something goes wrong

| What you see | What to do |
| --- | --- |
| This walk goes through a wall here | Press *Another spot*, move the shot, make the box larger, or switch on *Rooms from your walk* |
| Somebody looks too near or too far away | Use *Nearer or farther* in their box |
| A wall swallows somebody's head or arm | Press *Keep in front of the walls* in their box and give the pictures |
| Somebody in the background should not be there | Hide them with the button in their box |
| A photo or furniture was cut out as a person | *Click a wrong piece away*, then click it |
| Too dark or too bright | Press *Set brightness*, or use *Exposure* |
| Blender was closed while people were cut out | That work ends together with Blender, and its files are free. Open the film again and press *Cut me out* |
| The render was stopped | Press *Go on*. Finished pictures are kept |
| The picture is too soft or too dark in the corners | Change or switch off *Post-processing* |
| The cutout was stopped | Press *Cut me out* again. It goes on after the last finished step of following you, it does not start from nothing |
| "Not enough room" while cutting out | The big pictures lie in the clip's cutout folder while it works. Free the space it names, or set *Cutout detail* to *Good* |
| The graphics card runs out of memory while cutting out | Close other programs that use it and set *Cutout detail* to *Fast* |

## Licences

The add-on is GPL 3 or later. The AI models are not part of it and are fetched from their own sources. MatAnyone 2 (NTU S-Lab License 1.0), SAM2Matting (CC BY-NC-SA 4.0) and Depth Anything V2 Large (CC BY-NC 4.0) are **not for commercial use**. SAM 3D Body is under Meta's SAM License. Grounding DINO and SAM 2.1 are Apache 2.0. EoMT-DINOv3 is published by its makers under MIT and builds on Meta's DINOv3, which has a licence of its own. Depth Anything V2 has its licence on its page. The VHS effect is ntsc-rs by valadaptive (MIT, ISC and Apache 2.0). Scans of concrete, wood, plaster and jute are from Poly Haven (CC0).
