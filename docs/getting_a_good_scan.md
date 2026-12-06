# Getting a good scan of your 8mm and Super 8 films

The restoration in this repo can only work with what the scan gives it. It can steady a shaky picture, even out
flicker, remove dust, clean up grain, fix color and make motion twice as smooth. It cannot bring back picture that the
scanner cut off, frames that were thrown away, or detail that was compressed or "cleaned" away before you got the file.

So the goal is simple: **get every frame, the whole frame, at its real speed, with as little processing as possible.**
Prices below are approximate and were checked in December 2026. They change often, so always check the current price.

## The short version

1. Find a lab that scans **frame by frame** (each frame is photographed on its own), not one that films a projector screen.
2. Ask for **overscan** (the edges and sprocket holes visible), the **native frame rate** (usually 16 or 18 fps), a
   **flat or "log" scan with no lab restoration**, and a **ProRes** file at **1080p or better**.
3. Do not run fragile or vinegar-smelling film through a projector first. Let the lab handle it.
4. When the files come back, check them (last section) before you throw anything away or pay for more reels.

## 1. What to ask the lab for

Copy this into your email and adjust it. Each line has a plain explanation under the list.

```
Hello, I would like a quote to scan my home movies. Please confirm you can do the following:

- Film: [Regular 8 / Super 8], about [N] reels, roughly [N] feet in total. [Silent / some with sound]
- Method: frame-by-frame scan (no projector or real-time telecine).
- Resolution: at least 1920x1080 (HD); 2K or 4K if the price difference is reasonable.
- Framing: overscan, with the full image and the edges/perforations visible. No cropping.
- Frame rate: native speed, one video frame per film frame (16 or 18 fps, or 24 fps for sound reels).
  No added or duplicated frames, no conversion to 25 or 30 fps.
- Image: flat / log or "best light" scan. No noise reduction, no sharpening, no stabilization,
  no dust removal, no scene-by-scene grading. I will restore it myself.
- File: Apple ProRes 422 HQ (or ProRes 4444, or DPX/TIFF image sequence). Not MP4/H.264.
- One file per reel, named so I can match it to the reel.
- Delivery: on a hard drive or by download link. Please tell me the total size in GB.
- Please return my original film, and tell me if you find any reel too damaged to scan.
```

What each line means:

- **Frame by frame**: the scanner takes a separate picture of each frame. Recording a projected image off a screen gives
  flicker and blur that no software fully removes. Even mail-in services advertise frame-by-frame for this reason
  ([Legacybox help](https://help.legacybox.com/en-US/how-do-you-convert-film-what-is-the-quality-476994)).
- **Resolution**: 1080p is the useful minimum. 8mm frames are tiny, so 2K is a real step up; 4K helps less but costs
  only a little more at some labs. Note for this repo: restoration time grows with the pixel count, so a 4K scan takes
  several times longer to restore than 1080p (a 1080p reel already takes about 10 hours on an 8 GB laptop GPU). A good
  plan is a 2K or 4K master for keeping, plus a 1080p ProRes copy to restore. Regular 8 tops out lower than Super 8 on some scanners (Chicago Film Archives lists
  3.3K as its maximum for Regular 8, [price list](https://chicagofilmarchives.org/services/film-transfers)).
- **Overscan**: the scanner shows a bit beyond the picture, so nothing is cut off. Professional labs offer "overscan, full format, framed or matted"
  ([Pro8mm](https://www.pro8mm.com/pages/scanning-film-to-digital)); cheap tiers often use a fixed cropped 4:3 frame.
- **Native frame rate**: home movies were mostly shot at 16 fps (Regular 8) and 18 fps (Super 8)
  ([International Documentary Association](https://www.documentary.org/feature/use-and-abuse-home-movies-documentaries);
  [Kodak format sheet](https://www.kodak.com/content/products-brochures/Film/Film-Format-Choices-Infographic.pdf)).
  Super 8 sound films were often 24 fps. If a lab "converts" to 25 or 30 fps it repeats or blends frames, and that
  makes the motion smoothing in this repo worse, not better
  ([Broadcast Bridge on frame sampling vs blending](https://www.thebroadcastbridge.com/content/entry/11180/narrow-gauge-film-use-by-documentarians-part-2?cat_id=2)).
  Labs that do this right list 16p and 18p options ([Pro8mm](https://www.pro8mm.com/pages/scanning-film-to-digital)).
- **Flat / log, no restoration**: a flat scan looks dull and grey on purpose; it keeps detail in the darks and the
  brights so it can be corrected later. Pro8mm describes its log scan as flat "so that the digital file will not miss
  any of the detail" ([Pro8mm](https://www.pro8mm.com/blogs/blog/now-offering-color-corrected-plus-for-log-scanning)).
  Lab noise reduction and sharpening cannot be undone and they confuse the denoise and dust steps here. "Best light"
  (one gentle setting for the whole reel) is an acceptable second choice. Some labs let you get both a log and a graded
  version.
- **ProRes or image sequence**: these keep nearly all the detail. MP4/H.264 throws detail away to make small files, and
  the compression blocks look like dirt to a dust remover. Expect large files: roughly 1 to 5 GB per minute for ProRes
  at HD to 4K, so plan for a hard drive. (This is a rough figure; ask the lab for the real size.)
- **One file per reel, delivery and return**: makes it easy to track which reel is done, and you keep your originals.

## 2. Where to get it scanned

### Professional frame-by-frame labs

These labs use machines such as the Lasergraphics ScanStation and give you the choices above.

- **Gamma Ray Digital** (Boston, USA): scans Regular 8, Super 8 and related formats up to 6.5K with "full overscan",
  delivers DPX or ProRes 4444/422 HQ at no extra charge for ProRes, stabilizes on the perforation edge
  ([small gauge page](https://www.gammaraydigital.com/services/SmallGaugeScanning)). No public per-foot price; ask for
  a quote. Ask them to switch off the stabilization if you want the raw frame.
- **Pro8mm** (Los Angeles, USA): tiers from a basic 720p MP4 with fixed 4:3 framing and best-light color up to 6.5K
  with overscan, 16p or 18p, ProRes, DPX or TIFF, and log or graded color
  ([scanning page](https://www.pro8mm.com/pages/scanning-film-to-digital)). The store listed about $0.62 to $2 per foot
  depending on tier ([product page](https://www.pro8mm.com/products/scan-super-8mm-8mm-to-digital)); check current price.
  Note: the basic tier is not what you want here.
- **Cinelab** (Massachusetts, USA): lists 8mm scanning from HD to 4K, including 4K overscan
  ([cinelab.com](https://www.cinelab.com/)). Scan-only prices are in a PDF; minimum charges apply under 500 ft
  ([pricing](https://www.cinelab.com/pricing)). Check current price.
- **Chicago Film Archives** (nonprofit, USA): published rates for 8mm and Super 8 of about $0.60/ft (HD), $0.85/ft (2K)
  and $1.00/ft (4K), $100 order minimum ([price list](https://chicagofilmarchives.org/services/film-transfers)).
  Its pixel sizes are for cropped output, so ask for overscan.
- **Archival Works** (USA): from about $0.45/ft plus a setup fee; the ProRes 4444 master is in a higher tier
  ([pricing](https://archivalworks.com/film-scan-pricing)).

A 50 ft Super 8 reel runs about 3 minutes 20 seconds at 18 fps
([Kodak](https://www.kodak.com/content/products-brochures/Film/Film-Format-Choices-Infographic.pdf)), so at
$0.60 to $1.00 per foot one small reel costs roughly $30 to $50 at these labs, plus minimums, drives and shipping.

**Pros**: everything this pipeline needs. **Cons**: costs more, shipping film abroad has risk, minimum orders.

### Mail-in consumer services (Legacybox, Kodak Digitizing, ScanCafe, Capture and similar)

Easy and cheap, but usually not raw enough for restoration:

- Legacybox and Kodak Digitizing both say they capture film at **480p (standard definition)** in 4:3
  ([Legacybox](https://help.legacybox.com/en-US/how-do-you-convert-film-what-is-the-quality-476994),
  [Kodak Digitizing](https://kodakdigitizing.gorgias.help/en-US/how-do-you-convert-film-what-is-the-quality-314673)).
  That is below the 1080p minimum. Legacybox does not take sound film.
- ScanCafe lists about $0.34/ft but 1280x720 for 8mm and Super 8
  ([ScanCafe](https://www.scancafe.com/pricing/filmpricecomparison)).
- Capture lists about $19.99 per reel for the first 100 ft plus $0.20 per extra foot and delivers downloadable video
  files, not ProRes ([Capture](https://www.capture.com/services/super8-to-digital)).

**Pros**: cheap, simple, good enough for a quick look at what is on the reels.
**Cons**: low resolution, compressed MP4, fixed crop, and often no choice of frame rate or of their own "enhancement".
If you go this way, ask in writing for the frame rate, the codec and whether edges are cropped before you send film.

### A local lab in your country

Shipping old film is a real risk, so a good local lab is often the best choice. Search for "8mm film scanning" (or the
local words for it) plus your city, then ask each one:

- Which scanner do you use, and is it frame by frame? (A named film scanner is a good sign; "we project and record" is not.)
- Can you deliver overscan, at the native 16/18 fps, as ProRes, with no noise reduction or cropping?
- Can I see a sample file (not a YouTube video) from a home movie you scanned?
- How do you handle shrunken, brittle or vinegar-smelling film? Do you clean film first?
- What is the price per foot or per minute, and are cleaning, splicing and the drive extra?

**Israel**: Studio HanaBi in Rishon LeZion scans Regular 8 and Super 8 frame by frame at 2K or 4K, about 30 ILS per
scanned minute (about 105 to 120 ILS per typical reel), +20 ILS for sound
([price page](https://studiohanabi.com/?p=14371), [site](https://studiohanabi.com/en)). Their standard service includes
stabilization and color correction, so ask for the raw flat scan at native speed, and ask which codec you will get.
Other Israeli shops advertise projection or telecine transfers as well as frame-by-frame
([example price table](https://www.hon.co.il/?p=113933)); make sure you are ordering frame-by-frame.

## 3. Doing it yourself

### Consumer frame-by-frame scanners

These are real frame-by-frame machines, but they are built for "plug in and watch", not for restoration.

- **Kodak REELS**: 8 MP sensor, about 2 frames per second, so a 400 ft reel takes nearly 4 hours. Output is an MP4 at
  1296p, **20 fps**, with automatic exposure and white balance by default
  ([Digital Camera World review](https://www.digitalcameraworld.com/reviews/kodak-reels-film-digitizer-review)).
  The file is lossy 8-bit H.264 with the gamma baked in ([Tingopix comparison](https://tingopix.github.io/kodak-reels-differences/)),
  and the sensor sees the whole film but the output is a digital crop of it
  ([Hackaday](https://hackaday.com/2023/08/23/improving-a-kodak-film-digitizer)). Users report compression noise
  ([Best Buy reviews](https://www.bestbuy.com/site/reviews/kodak-reels-film-scanner-and-converter-for-8mm-and-super-8-film-black/6529138)).
  Community firmware raises resolution and bit-rate ([ProVideo Coalition](https://www.provideocoalition.com/kodak-reels-8mm-film-to-video-scanner-unofficial-firmware-mods-allow-higher-resolution-bitrate-than-the-stock-version/)).
  Roughly $350 to $420 in the US; it can also be rented ([Lensrentals](https://www.lensrentals.com/rent/kodak-reels-film-digitizer-for-8mm-super-8-film)).
  Check current price. Do not confuse it with the different "Kodak Reelz" made by a licensee.
- **Wolverine MovieMaker Pro**: 1080p MP4, listed at 20 fps, auto or manual exposure, reels up to 9 inches
  ([Lensrentals](https://www.lensrentals.com/buy/wolverine-moviemaker-pro-8mm-super-8-converter)). Some buyers report
  stalls and jams ([library guide](https://stmalib.org/library-services/memory-labs/transfer-8mm-super-8)). Older
  Wolverine models wrote 30 fps files of 16 fps film, which then had to be slowed down in an editor
  ([Adobe forum](https://community.adobe.com/t5/premiere-elements/wolverine-moviemaker-960x720-h-264-mp4-30fps-gt-16fps/td-p/9209318)).
  Check current price.
- **Reflecta Super 8 scanner** (sold in Europe): about 18 fps capture into motion-JPEG AVI, effective sharpness close to
  standard definition, skipped frames reported, and discontinued in 2019
  ([filmscanner.info test](https://filmscanner.info/en/ReflectaSuper8Scanner.html)). Only worth it second hand and cheap.

**Honest summary**: fine for seeing what is on your reels and for films nobody will restore. For this pipeline they are
a compromise: compressed files, a crop, auto exposure that "pumps" between scenes, and 20 fps files whose speed may not
match how the film was shot (ask the AI in this repo to check the motion looks natural). If you use one, set exposure
to manual, frame the picture as wide as it allows, and keep the original file.

### Hobbyist DIY scanners

Converted projectors and home-built machines with a Raspberry Pi HQ camera or a mirrorless camera can produce
excellent raw frames, often better than any consumer box, because you control exposure, framing and file format.
Examples: [Kinograph](https://kinograph.cc/) (open source; its current version targets 16mm and 35mm and v2 is in
development), [Super8FilmScanner](https://github.com/stuartpittaway/Super8FilmScanner), a
[converted projector scanner](https://github.com/jank324/8mm-film-scanner), and builds featured by
[Raspberry Pi](https://www.raspberrypi.com/news/how-to-make-a-raspberry-pi-film-scanner/) and
[Hackster](https://www.hackster.io/news/anton-gutscher-s-8mm-film-scanner-uses-a-raspberry-pi-in-a-3d-printed-housing-to-digitize-old-films-a4a4c9bb58bc).
Costs vary widely (often a few hundred dollars in parts plus many evenings); check current parts prices.
**Not for a non-technical person**, and a converted projector shares a projector's risks for fragile film.

## 4. Handling old film before scanning

- **Do not project it first.** The US National Film Preservation Foundation says: "resist the impulse to view your film
  with a projector. Projectors will inflict additional damage to films already weakened by shrinkage, tears, or decay"
  ([Film Preservation Guide, ch. 3](https://www.filmpreservation.org/userfiles/image/PDFs/fpg_3.pdf)). A scan is your
  chance to see it once, safely.
- **Smell the can.** A vinegar smell means the acetate base is breaking down (vinegar syndrome). Later it shrinks,
  goes brittle and warps, and may become impossible to scan without damage
  ([US National Archives](https://unwritten-record.blogs.archives.gov/2020/06/19/film-preservation-101-why-does-this-film-smell-like-vinegar/)).
  Scan these reels first, tell the lab, and keep them apart from the others.
- **Shrinkage.** Shrunken film no longer fits sprocket teeth, which is why sprocketless scanners (like the ScanStation)
  are kinder to it. Tell the lab if the film feels stiff, curled or does not lie flat.
- **Splices.** Old tape and cement splices dry out and break. Labs check and remake weak splices before scanning; ask if
  this is included ([NFPF guide](https://www.filmpreservation.org/userfiles/image/PDFs/fpg_3.pdf)).
- **Cleaning.** Leave it to the lab unless you know how: wrong cleaners damage film, and film cleaner must not be used
  on magnetic sound stripes ([NFPF guide](https://www.filmpreservation.org/userfiles/image/PDFs/fpg_3.pdf)). Hold film
  by the edges only, ideally with cotton gloves.
- **Storage until then.** Keep reels cool and dry, out of attics, basements and hot cars
  ([US National Archives](https://unwritten-record.blogs.archives.gov/2020/06/19/film-preservation-101-why-does-this-film-smell-like-vinegar/)).
- **Label every reel** (a number on the can and on a list) so you can match files to reels later.

## 5. Checking the scan you got

Do this on the first reel before you send the rest.

- **Resolution**: in Windows, right-click the file, Properties, Details. Look at "Frame width" and "Frame height".
  You want at least 1920 x 1080 (or 1440 x 1080 for a 4:3 picture).
- **Frame rate**: on the same Details tab, "Frame rate" should be 16, 18 or 24 (sometimes written 16.00 or 18.00).
  25, 29.97 or 30 usually means frames were added.
- **Duplicated frames**: open the file in a player that can step one frame at a time (in VLC, press `E`). Pick a
  moment with motion and step forward 20 frames. Every step should show a slightly different picture. If the same
  picture appears twice in a row in a regular pattern, frames were duplicated. If you see two pictures blended
  together like a ghost, frames were blended.
- **Speed**: people should walk at a natural pace. Too fast means 16/18 fps film was played as 24 or 30 fps.
- **Edges**: you should see a thin border beyond the picture and, with overscan, part of a sprocket hole. If the
  picture fills the screen edge to edge with nothing around it, it was cropped.
- **Processing**: a raw scan looks a little soft, grainy and maybe dull. If it looks waxy, plastic or "too clean",
  or the frame is already perfectly still, the lab applied noise reduction or stabilization.
- **Codec**: ProRes files are usually `.mov` and large (gigabytes for a few minutes). A small `.mp4` is compressed.

You do not have to do this alone: put the file in `my_reels/scans/` and ask the AI in this repo to check it. It can count
unique frames, read the frame rate and codec, and spot duplicates, crops and heavy processing for you.
