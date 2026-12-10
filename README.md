# (Unofficial) Python port of Nimin Fetish Fantasy
<b><i>WARNING: PORN</i></b>

&#124; <a href="https://www.furaffinity.net/view/12638483/">Original game (Removed)</a> &#124; <a href="https://github.com/ajdelguidice/nimin-source/blob/main/1391224403.xadera_nimin_fetish_fantasy_v0.975.swf">Backup copy</a> &#124; <a href="https://github.com/ajdelguidice/nimin-source">Decompiled source code</a> &#124;

<b>DISCLAIMER:</b> This project has nothing to do with the original authors. DO NOT contact them about issues with this port, they will have no idea what you are even talking about. I do not claim any part of the original game as my own, however anything I added to the game is mine.

This port was made mostly for personal use. This is mostly a bug fix and quality of life port (I have added some small content but I will not be doing anything big). The game's interface theming is a work in progress but all of the functionality works properly.

All save files made by the original game are compatible with this port, they just need to be moved into the nimin_saves directory (created on first launch). Most of the save files made by this port are compatible with the original game if saved in the correct format (.sol or .nim) with two major caviats:

1. This port adds some extra data that will be lost if resaved with the original game,
2. Some settings will make the save files completely incompatible (these are marked in their tooltips).

<br><b>Use the version of as3lib that is designated in the release notes of the version you are using.</b> This project uses a testing module for its graphical interface which doesn't retain compatibility between versions.

Note: pyminlib/html_parser.py is a modified version of tkhtmlview's html_parser.py (original license included in the file) which allows for the in game wiki's page links to work. This is an optional dependency and SHOULD NOT be installed outside of this game's virtual environment. It has the potential for arbitrary code execution from html strings if abused and could lead to incompatibility with other things because it does not do its thing in a standard way.

## Requirements
<b>Python >= 3.10</b> (Pymin 1.0.7+)

> tkinter
> <br><a href="https://pypi.org/project/as3lib/">as3lib</a>
> <br>A C compiler recognised by setuptools (ex: gcc, clang, MSVC)

<b>Windows requirements:</b>
> PyLauncher
> <br>MSBuild

## Installation
I have included a script in this repo that will set everything up for you. This is the only supported method of installation. Basic usage is as follows:

- Install and set up the game
```
python pyminvenvscript.py install
```

- Update the game and its dependencies
```
python pyminvenvscript.py update
```

- Run the game
```
python pyminvenvscript.py run
```
