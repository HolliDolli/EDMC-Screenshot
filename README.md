# EDMC-Screenshot
A plugin for EDMC that detects screenshot events and converts them to JPEG (default) or PNG format

* Metadata is embedded in every converted file: system, body/station, planetary coordinates (latitude, longitude, altitude, heading), ship (type, name, ident), commander, game mode and timestamp
  * JPEG: EXIF mapped onto fields Windows Explorer shows under Properties > Details, plus XMP with every value as its own field (`ed:*`)
    * Title: system / body, Subject: station or body, Authors: CMDR, Tags: system, body, station, ship
    * Camera maker: ship type, Camera model: ship name / ident, Date taken: journal timestamp
    * GPS latitude / longitude / altitude / direction: planetary coordinates (photo tools will place these on an Earth map)
    * Comments: heading, game mode, StarPos, SystemAddress
  * PNG: text chunks (`ED:*`) and XMP

* The plugin takes the existing screenshot file and generate a new name based on the selected mask
* The converted file can be saved to a different directory or drive from the orginal file. 
* The original file can optionally be deleted after conversion
* The plugin can trigger screenshots on a timer
* Displays the image and a preset crop
* Click on the crop so save the crop

![Screenshot](example.png)

## Viewing the metadata – exiftool required

> **To see *all* embedded metadata you need [ExifTool](https://exiftool.org/)** (or another metadata viewer such as XnView MP or digiKam).
> The plugin itself does **not** need ExifTool – it writes the metadata on its own.

* **Windows Explorer** (Properties > Details) only shows the mapped standard fields of JPEG files (title, subject, authors, tags, camera = ship, GPS = planetary coordinates, comments). It shows **nothing** for PNG text chunks and none of the individual `ed:*` fields.
* **ExifTool** shows every field, e.g.:

```
exiftool -G1 -a "Artemis(Agrotera)_00001.jpg"
exiftool -XMP-ed:all "Artemis(Agrotera)_00001.jpg"
```

Installation on Windows: download the Windows executable from https://exiftool.org/, rename `exiftool(-k).exe` to `exiftool.exe` and put it in a folder on your `PATH`.

## Renaming existing screenshots – rename_screenshots.py

A standalone script (no EDMC needed, Python 3; Pillow optional for reading the EXIF capture time) that compares a screenshot directory with the Elite Dangerous journal and renames each picture after the system you were in when it was taken.

```
python rename_screenshots.py "D:\Pictures\Elite"            # dry run: only shows what would happen
python rename_screenshots.py "D:\Pictures\Elite" --apply    # really rename, writes rename_log.csv
python rename_screenshots.py --undo "D:\Pictures\Elite\rename_log.csv"
```

* Capture time: EXIF DateTimeOriginal if present, otherwise the older of file creation / modification time
* System: a journal `Screenshot` event within 10 s (also gives the body), otherwise the last `Location` / `FSDJump` / `CarrierJump` before that time; pictures taken outside a journal session are left alone
* Options: `--pattern "{system}({body})_{datetime}"` (fields: `system body date time datetime orig`, default `{system}_{datetime}`), `--journal DIR`, `--tolerance SECONDS`, `-r` for subdirectories
* Handles BMP, JPG and PNG; existing names are never overwritten (a `_2`, `_3` … suffix is added)

# Installation
Download the [latest release](https://github.com/NoFoolLikeOne/EDMC-Screenshot/releases), open the archive (zip) and extract the folder  to your EDMC plugin folder.

To install a downloaded plugin:

* On the Plugins settings tab press the “Open” button. This reveals the plugins folder where this app looks for plugins.
* Open the .zip archive that you downloaded and move the folder contained inside into the plugins folder.

You will need to re-start EDMC for it to notice the plugin.

## Configuration
Go to file/settings and put in: 
* the directory where the screenshots are stored in game
* the directory where you want the converted screenshots to go
* Choose whether to delete the original file
* Group files by system directory
* Hide the user interface
* Choose a file mask (the extension follows the selected format)
* Choose the file format: JPEG (default, quality 95) or PNG
* Instruct the timer to use High Res Screenshots (not recommended)
* Enable Debugging (not recommended)  C:\Users\YOURUSERNAME\AppData\Local\Temp\EDMarketConnector.log

# To Do
* Add defensive code in case the directories do not exist or are otherwise invalid
* Add option to have a high and low res version when the game saves hi resolution
* Add an options to save thumbnails
* Option to add planetery coordinates to the file name
* Configure additional crops


# Elite Dangerous Screenshot event format

``` Event format
{
  "timestamp": "2017-08-26T03:12:19Z",
  "event": "Screenshot",
  "Filename": "\\ED_Pictures\\Screenshot_0255.bmp",
  "Width": 1920,
  "Height": 1080,
  "System": "Ceos",
  "Body": "New Dawn Station"
}
```
