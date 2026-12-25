#!/usr/bin/env python
from io import StringIO
from pathlib import Path, PurePath
from shutil import rmtree, copytree, copyfile
from urllib.request import urlopen
import configparser
import os
import platform
import ssl
import subprocess
import sys
import tempfile
import zipfile


CURRENT_DIRECTORY = Path(__file__).resolve().parent
CURRENT_CONFIG_VERSION = 3

if not CURRENT_DIRECTORY:
    raise Exception('Path is empty. Exiting to avoid problems.')

DEFAULT_VENV_PATH = CURRENT_DIRECTORY / 'Pymin-venv'


def getRedirectURL(url):
    return urlopen(url).geturl()


class OverrideDev:
    def __enter__(self):
        self.dev = config['isDevEnv']
        config['isDevEnv'] = False

    def __exit__(self, *args):
        config['isDevEnv'] = self.dev


class TextObject:
    def __init__(self):
        self.text = StringIO()

    def clear(self):
        self.text.close()
        self.text = StringIO()

    def get(self):
        return self.text.getvalue()

    def add(self, value):
        self.text.write(value)

    def close(self):
        self.text.close()


class Args:
    # These were put into a class to work around an issue with global variables
    # TODO: Ignore whitespace between table/array keys
    def ParseInner(value):
        # string
        if value.startswith(('"', "'")) and value.endswith(('"', "'")):
            return value[1: -1]
        # int
        if value.isnumeric() or (value[0] == '-' and value[1:].isnumeric()):
            return int(value)
        # float
        if set(value) - {'.', '-', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0'} == set() and value.count('.') == 1:
            return float(value)
        # true
        if value.lower() == 'true':
            return True
        # false
        if value.lower() == 'false':
            return False
        # Unknown
        return value

    def ValidateKey(key):
        if key.startswith(('"', "'")) and key.endswith(('"', "'")):  # TODO: Validate these
            return key
        # Bare keys
        if len(key) == 0:
            raise Exception('TOML bare keys can not be empty.')
        if set(key.lower()) - {'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '_', '-'} != set():
            raise Exception('TOML bare keys can only contain ASCII letters, ASCII digits, underscores, and dashes.')
        return key

    def ParseTable(strio):
        table = {}
        ParseKey = True
        key = TextObject()
        value = TextObject()
        while (char := strio.read(1)) != '}':
            # No character means end of stream
            if char == '':
                print('Warning: Table was never closed.')
                break
            if char == '{':
                if ParseKey:
                    raise Exception('Tables can not used as keys as they can not be parsed.')
                table[Args.ValidateKey(key.get())] = Args.ParseTable(strio)
                key.clear()
            elif char == '[':
                if ParseKey:
                    raise Exception('Arrays can not used as keys as they can not be parsed.')
                table[Args.ValidateKey(key.get())] = Args.ParseArray(strio)
                key.clear()
            elif char == ',':
                # Arrays and tables parse separately so avoid writing an empty value
                if value.get() != '':
                    table[Args.ValidateKey(key.get())] = Args.ParseInner(value.get())
                value.clear()
                key.clear()
                ParseKey = True
            elif char == ':':
                ParseKey = False
            elif ParseKey:
                key.add(char)
            else:
                value.add(char)
        # Write final value if there isn't a trailing comma
        if value.get() != '':
            table[Args.ValidateKey(key.get())] = Args.ParseInner(value.get())
        key.close()
        value.close()
        return table

    def ParseArray(strio):
        arr = []
        value = TextObject()
        while (char := strio.read(1)) != ']':
            # No character means end of stream
            if char == '':
                print('Warning: Array was never closed.')
                break
            if char == '[':
                arr.append(Args.ParseArray(strio))
            elif char == '{':
                arr.append(Args.ParseTable(strio))
            elif char == ',':
                # Arrays and tables parse separately so avoid writing an empty value
                if value.get() != '':
                    arr.append(Args.ParseInner(value.get()))
                value.clear()
            else:
                value.add(char)
        # Write final value if there isn't a trailing comma
        if value.get() != '':
            arr.append(Args.ParseInner(value.get()))
        value.close()
        return arr

    def Parse(value, expectedType):
        if expectedType is bool:
            if value.lower() == 'true':
                return True
            if value.lower() == 'false':
                return False
        if expectedType is list:
            with StringIO() as text:
                text.write(value)
                text.seek(1)
                return Args.ParseArray(text)
        if expectedType is dict:
            with StringIO() as text:
                text.write(value)
                text.seek(1)
                return Args.ParseTable(text)
        return expectedType(value)


class TOML:
    # These were put into a class to work around an issue with global variables
    def Value(value):
        if isinstance(value, PurePath):
            value = str(value).replace('\\', '/')
        if isinstance(value, str):
            return f'"{value}"'
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if isinstance(value, (list, tuple)):
            return TOML.Array(value)
        if isinstance(value, dict):
            return TOML.Table(value)
        return f'{value}'

    def Table(value):
        with StringIO() as text:
            text.write('{')
            for k, v in value.items():
                text.write(f'{k} = {TOML.Value(v)},')
            temp = text.getvalue()
            if temp.endswith(','):  # TODO: Make this better
                return temp[:-1] + '}'
            return temp + '}'

    def Array(value):
        with StringIO() as text:
            text.write('[')
            for i in value:
                text.write(f'{TOML.Value(i)},')
            text.write(']')
            return text.getvalue()

    def dictToTOML(valDict):
        nontables = []
        tables = []
        for k, v in valDict.items():
            if isinstance(v, dict):
                tables.append(k)
            else:
                nontables.append(k)
        with StringIO() as text:
            for k in nontables:
                text.write(f'{k} = {TOML.Value(valDict[k])}\n')
            for k in tables:
                text.write(f'\n["{k}"]\n' if str(k).find('.') != -1 else f'\n[{k}]\n')
                for k2, v2 in valDict[k].items():
                    text.write(f'{k2} = {TOML.Value(v2)}\n')
            return text.getvalue()

    def write(file, valDict):
        with open(file, 'w') as f:
            f.write(TOML.dictToTOML(valDict))


if sys.hexversion < 0x030b0000:
    import tomli
    TOML.readFile = tomli.load
else:
    import tomllib
    TOML.readFile = tomllib.load


class VenvRunner:
    INSECURE_SSL_CONTEXT = ssl._create_unverified_context()

    @property
    def env(self):
        return self._environ

    @property
    def sslContext(self):
        return VenvRunner.INSECURE_SSL_CONTEXT if config['noSSLVerify'] or '--unverified' in sys.argv else None

    @property
    def path(self):
        return self._venv

    @path.setter
    def path(self, value):
        self._venv = value
        self.env['UV_PYTHON'] = self.python

    @property
    def python(self):
        if platform.system() == 'Windows':
            return os.path.join(self.path, 'Scripts', 'python.exe')
        return os.path.join(self.path, 'bin', 'python')

    @property
    def pipCommand(self):
        if config['uvGlobal']:
            return ('uv', 'pip')
        if config['uvLocal']:
            return (self.python, '-m', 'uv', 'pip')
        return (self.python, '-m', 'pip')

    def __init__(self):
        self._environ = os.environ.copy()

        if platform.system() == 'Darwin':
            print('Warning: This script is untested on darwin (MacOS), things might be broken.')
            '''
            This script should not need this because it doesn't use os.fork but it's here just in case.
            https://docs.python.org/3/library/urllib.request.html
            Warning:

            On macOS it is unsafe to use this module in programs using os.fork() because
            the getproxies() implementation for macOS uses a higher-level system API.
            Set the environment variable no_proxy to * to avoid this problem (e.g.
            os.environ["no_proxy"] = "*").
            '''
            self.env['no_proxy'] = '*'

    def getLocalPath(self, path):
        # return os.path.join(self.path, *path)
        return self.path / path

    def createLocalDirectory(self, directory: str | PurePath = None):
        if directory is None:
            path = self.path
        else:
            path = self.getLocalPath(directory)
        if path.is_dir():
            return 1
        if path.exists():
            print('Path exists but is not a directory.')
            return -1
        path.mkdir(parents=True)

    def runWithEnv(self, *args):
        subprocess.run(args, env=self.env)

    def runWithPython(self, *args):
        self.runWithEnv(self.python, *args)

    def pip(self, *args):
        self.runWithEnv(*self.pipCommand, *args)

    def pipInstall(self, *args):
        self.pip('install', *args)

    def pipUpdate(self, *args):
        self.pip('install', '-U', *args)

    def pipUninstall(self, *args):
        self.pip('uninstall', *args)

    def create(self):
        # Sets up the virtual environment
        if self.path == self.path.parent:
            raise Exception('Root directory can not be used for venvpath.')
        print('Creating the environment...')

        self.createLocalDirectory()  # Create directory

        # Create virtual environment
        if config['uvGlobal']:
            subprocess.run(('uv', 'venv', self.path))
        else:
            subprocess.run(('python', '-m', 'venv', self.path))

        # Create config
        move = False
        if (CURRENT_DIRECTORY / 'pymin.toml').exists() and self.path == DEFAULT_VENV_PATH:
            inp = input('Would you like to move the existing config into the created venv? (y/N)').lower()
            if inp == 'y':
                move = True
        global cfgloc
        if move:
            config['path'] = ''
            cfgloc = self.getLocalPath('pymin.toml')
            TOML.write(cfgloc, config)
            (CURRENT_DIRECTORY / 'pymin.toml').unlink(missing_ok=True)
        else:
            config['path'] = str(self.path)

        # Create game directory
        self.createLocalDirectory('Pymin')
        print('Done')

        self.downloadAndInstallGameZip()

    def downloadAndInstallGameZip(self):
        # TODO: Don't upgrade game if the game version is the same as what is being installed
        if '--version' in sys.argv:
            versiontag = sys.argv[sys.argv.index('--version') + 1]
        else:
            versiontag = getRedirectURL('https://github.com/ajdelguidice/pymin/releases/latest').split('/')[-1]

        with tempfile.TemporaryFile(mode='w+b') as file:
            print('Downloading game release archive...')
            with urlopen(f'https://github.com/ajdelguidice/pymin/archive/refs/tags/{versiontag}.zip', context=self.sslContext) as urlfile:
                file.write(urlfile.read())
            print('Done')

            self.installFromZip(file, versiontag)

    def installFromZip(self, file, versionTag):
        print('Extracting components from zip file...')
        with zipfile.ZipFile(file) as zipFile:
            filelist = zipFile.namelist()
            ziproot = filelist[0].split('/')[0]
            self.installFromZip_Game(zipFile, f'{ziproot}/Pymin.py')
            self.installFromZip_Changelog(zipFile, f'{ziproot}/Changelog')

            # Install/update requirements
            requirementsName = f'{ziproot}/requirements.txt'
            if requirementsName in filelist:
                self.installFromZip_Requirements(zipFile, requirementsName)
            else:
                self.installFromZip_GetReleaseRequirements(versionTag)

            # Some releases didn't include this file
            htmlParserName = f'{ziproot}/pyminlib/html_parser.py'
            if htmlParserName in filelist:
                self.installFromZip_patchTkhtmlview(zipFile, htmlParserName)

            # Some releases didn't have this
            ttkThemeName = f'{ziproot}/nimin-ttk-theme/'
            if ttkThemeName in filelist:
                self.installFromZip_TtkTheme(zipFile, ttkThemeName)

            # Support for some older releases (requirements won't be installed unfortunately)
            old_FunctionExtensionsName = f'{ziproot}/pyminlib/FunctionExtensions.py'
            if old_FunctionExtensionsName in filelist:
                print('Warning: pyminlib/FunctionExtensions.py detected in archive. This indicates you are trying to install an unsupported release which might not install correctly.')
                with zipFile.open(old_FunctionExtensionsName) as f:
                    self.getLocalPath('Pymin/pyminlib').mkdir(exist_ok=True)
                    self.getLocalPath('Pymin/pyminlib/FunctionExtensions.py').write_bytes(f.read())
                print('Extracted pyminlib/FunctionExtensions.py')

            old_as3toplevelName = f'{ziproot}/pyminlib/as3toplevel.py'
            if old_as3toplevelName in filelist:
                print('Warning: pyminlib/as3toplevel.py detected in archive. This indicates you are trying to install an unsupported release which might not install correctly.')
                with zipFile.open(old_as3toplevelName) as f:
                    self.getLocalPath('Pymin/pyminlib').mkdir(exist_ok=True)
                    self.getLocalPath('Pymin/pyminlib/as3toplevel.py').write_bytes(f.read())
                print('Extracted pyminlib/as3toplevel.py')

        print('Done')

    def installFromZip_Game(self, zipFile, memberName):
        if config['isDevEnv']:
            print('Skipped game install.')
            return

        with zipFile.open(memberName) as f:
            self.getLocalPath('Pymin/Pymin.py').write_bytes(f.read())

        print('Extracted game')

    def installFromZip_Changelog(self, zipFile, memberName):
        with zipFile.open(memberName) as f:
            self.getLocalPath('Pymin/Changelog').write_bytes(f.read())

        print('Extracted Changelog')

    def installFromZip_Requirements(self, zipFile, memberName):
        pipList = []
        with zipFile.open(memberName) as f:
            while (package := f.readline()):
                pipList.append(package)
        self.installFromZip_installRequirements(pipList)

    def installFromZip_GetReleaseRequirements(self, versionTag):
        pipList = []
        with tempfile.TemporaryFile(mode='w+b') as file:
            with urlopen(f'https://github.com/ajdelguidice/pymin/releases/download/{versionTag}/requirements.txt', context=self.sslContext) as urlfile:
                file.write(urlfile.read())

            file.seek(0)

            while (package := file.readline()):
                pipList.append(package.decode('utf-8').strip('\n'))

        self.installFromZip_installRequirements(pipList)

    def installFromZip_installRequirements(self, pipList):
        if config['uvLocal']:
            print('Updating UV...')
            self.runWithPython('-m', 'pip', 'install', '-U', 'uv')
            print('Done')
        print('Updating dependencies...')
        temp = pipList.copy()
        if config['isDevEnv']:
            index = -1
            for i in range(len(temp)):
                if temp[i] == 'as3lib' or temp[i].startswith('as3lib=='):
                    index = i
                    break
            temp.pop(index)
            print('Skipped as3lib.')
        self.pipUpdate(*temp)

        # Update tkhtmlview this way because its dependencies are broken
        self.pipUpdate('tkhtmlview', '--no-deps')
        print('Reinstalled tkhtmlview because of broken dependencies.')

        if subprocess.check_output((self.python, '-c', 'from importlib.util import find_spec;import os;print(os.path.exists(find_spec("tkhtmlview").origin.replace("tkhtmlview/__init__.py","Mini_AMF-0.9.1.dist-info")))')).decode('utf-8').strip() == 'True':
            # Uninstall both just in case the installation was messed up.
            self.pipUninstall('Mini-AMF', 'as3lib-miniAMF')
            self.pipInstall('as3lib-miniAMF')
            print('Replaced Mini-AMF with as3lib-miniAMF.')
        print('Done')

    def installFromZip_patchTkhtmlview(self, zipFile, memberName):
        # Replaces tkhtmlview.html_parser with a modified one that can run python commands from href tags. Only use this inside of this project's virtual environment.

        if '--nohtmlparser' in sys.argv or config['noCustomHTMLParser']:
            print('Skipped patching tkhtmlview.html_parser')
            return

        temp = subprocess.check_output((self.python, '-c', 'import importlib.util;print(importlib.util.find_spec("tkhtmlview").origin.replace("__init__.py","html_parser.py"))')).decode('utf-8').strip()
        with zipFile.open(memberName) as f:
            Path(temp).write_bytes(f.read())
        print('Patched tkhtmlview.html_parser')

    def installFromZip_TtkTheme(self, zipFile, memberName):
        if (self.path / 'nimin-ttk-theme').exists():
            rmtree(self.path / 'nimin-ttk-theme')
        for fileName in zipFile.namelist():
            if fileName.startswith(memberName):
                zipFile.extract(fileName, self.path)
        # TODO: This leaves behind an empty directory, find a way to safely remove it
        (self.path / memberName).move(self.path / 'nimin-ttk-theme')
        print('Extracted ttk theme')

    def recreate_checkWithConfig(self, withconf):
        if not withconf or not cfgloc.exists():
            return False
        try:
            # Test if relative to venvpath. Raises ValueError if not.
            cfgloc.relative_to(self.path)
        except ValueError:
            print('Option "withConfig" specified but config not in venv. Config skipped.')
            return False
        return True

    def recreate(self, withconf, withsaves, withgameconf, source_tempdir: PurePath = None):
        if not self.path.is_dir():
            raise Exception(f'Directory "{self.path}" either doesn\'t exist or is not a directory.')
        if self.path == self.path.parent:
            raise Exception('Root directory can not be used for venvpath.')
        if not self.getLocalPath('Pymin/Pymin.py').exists():
            raise Exception('venvpath does not look like it contains a valid Pymin virtual environment.')
        withconf = self.recreate_checkWithConfig(withconf)
        if source_tempdir is not None:
            tempdir = source_tempdir
        elif withconf or withsaves or withgameconf:
            tempdir = Path(tempfile.mkdtemp())
        try:
            if withconf:
                copyfile(cfgloc, tempdir / 'pymin.toml')
            if withsaves:
                copytree(self.getLocalPath('Pymin/nimin_saves'), tempdir / 'nimin_saves')
            if withgameconf:
                copyfile(self.getLocalPath('Pymin/Nimin_Prefs.toml'), tempdir / 'Nimin_Prefs.toml')
            rmtree(self.path)
            with OverrideDev():
                self.create()
            if withconf:
                copyfile(tempdir / 'pymin.toml', cfgloc)
            if withsaves:
                copytree(tempdir / 'nimin_saves', self.getLocalPath('Pymin/nimin_saves'))
            if withgameconf:
                copyfile(tempdir / 'Nimin_Prefs.toml', self.getLocalPath('Pymin/Nimin_Prefs.toml'))
        except Exception as e:
            msg = 'Warning: Failed to recreate venv. '
            if tempdir is not None:
                msg += f'Temp directory at "{tempdir}" that contains files specified with the "--with-*" arguments was not deleted to minimise data loss. '
            # TODO: Try to recover
            raise Exception(msg + 'Manual intervential is required.') from e
        else:
            if source_tempdir is None and tempdir is not None:
                rmtree(tempdir)

    def updatePythonVersion(self):
        tempdir = Path(tempfile.mkdtemp())
        copytree(self.getLocalPath('Pymin'), tempdir / 'Pymin')
        try:
            self.recreate(True, False, False, tempdir)
        except Exception as e:
            raise Exception(f'An error has occurred during the python version change process. The temp directory at "{tempdir}" contains all backed up files. Manual intervention is required.') from e
        else:
            rmtree(self.getLocalPath('Pymin'))
            copytree(tempdir / 'Pymin', self.getLocalPath('Pymin'))
            rmtree(tempdir)
            config['pyInstalledVersion'] = platform.python_version()

    def executeCommand(self, command, arguments):
        if command in {'cfg-game', 'update', 'run', 'conv', 'recreate', 'uv', 'pip'} and not self.path.exists():
            raise Exception(f'"{command}" requires a valid virtual environment.')

        if command in {'help', '-h', '--help'}:
            self.command_help(arguments)
        elif command == 'docs':
            self.command_docs(arguments)
        elif command == 'migrate-config':
            self.command_migrateConfig(arguments)
        elif command == 'cfg':
            self.command_modifyConfig(arguments)
        elif command == 'cfg-game' and hasVenv:
            self.command_modifyGameConfig(arguments)
        elif command == 'install':
            self.command_create(arguments)
        elif command == 'update':
            self.command_update(arguments)
        elif command == 'run':
            self.command_runGame(arguments)
        elif command == 'conv':
            self.command_runConverter(arguments)
        elif command == 'recreate':
            self.command_recreate(arguments)
        elif command == 'uv':
            self.command_uv(arguments)
        elif command == 'pip':
            self.command_pip(arguments)
        else:
            raise Exception(f'Invalid command "{command}"')

    def command_help(self, args):
        print('Usage: <venvscript> [command] [args]\nCommands:\n\thelp\t\t\tDisplays this message.\n\tdocs\t\t\tAdvanced help information. Put a command after this one to display its docs.\n\tinstall\t\t\tCreates and sets up the virtual environment for the game.\n\tupdate\t\t\tUpdates the game and all of it\'s dependencies.\n\tcfg\t\t\tDisplay and modify the config. Arguments should be in the form "key=value". If no arguments are given, displays config.\n\tcfg-game\t\tDisplay and modify the game\'s config. Same as cfg arguments are formatted as "section.key=value". Only for pymin 12+.\n\tmigrate-config\t\tExplicitly migrate old config versions. Done automatically this script is updated.\n\trun\t\t\tRuns the game. Forwards all arguments.\n\tconv\t\t\tRuns the savefile converter built into the game. Takes no arguments.\n\trecreate\t\tDeletes everything and starts again.\n\tuv\t\t\tExecutes uv inside of the environment. Forwards all arguments.\n\tpip\t\t\tExecutes pip inside of the environment. Forwards all arguments.\n\ncfg/cfg-game parsing rules:\n\tMake sure to escape any special characters recognised by your terminal (ex: curly brackets in bash).\n\tDo not use brackets [ ] or curly brackets { } in keys. They are not parsed correctly.\n\tTables use the python format {key:value,} even though they are used as TOML.\n\nArguements {install, update, recreate}:\n\t--unverified\t\tTemporarily disables ssl verification.\n\t--nohtmlparser\t\tSkips installing the custom html parser once.\n\t--version\t\tThe release tag for pymin to install. ex: "--version <tag>" [default: latest]\n\nOther Command Specific Arguements:\n\t{install}\t--overwrite\t\tBypasses the overwrite restriction. Use at your own risk.\n\t{recreate}\t--with-config\t\tPreserves the config for this script (if stored in the venv)\n\t{recreate}\t--with-saves\t\tPreserves the nimin_saves directory.\n\t{recreate}\t--with-game-config\tPreserves the game\'s config.')

    def command_docs(self, args):
        print(getDocumentationPage(args[0] if len(args) else None))

    def command_migrateConfig(self, args):
        tempConf = ConfigUtils.getOldConfigValues()
        if not tempConf:
            print('Nothing to do.')
        config.update(tempConf)

    def command_modifyConfig(self, args):
        if not len(args):
            with StringIO() as text:
                for k, v in config.items():
                    text.write(f'{k}: {v}\n')
                print(text.getvalue())
            exit()
        CONFIG_TYPES = {
            'cfgVersion': int,
            'path': str,
            'pyInstalledVersion': str,
            'uvGlobal': bool,
            'uvLocal': bool,
            'defaultToRun': bool,
            'noSSLVerify': bool,
            'noCustomHTMLParser': bool,
            'isDevEnv': bool
        }
        for key, raw_value in (i.split('=') for i in args):
            if key in {'cfgVersion', 'pyInstalledVersion'} and not config['isDevEnv']:
                print(f'Warning: {key} is restricted and should not be changed. Skipping.')
                continue
            if key not in config:
                print(f'Warning: Key {key} does not exist.')
                continue
            try:
                value = Args.Parse(raw_value, CONFIG_TYPES[key])
            except Exception:
                print(f'Warning: Could not parse {key}. Skipping')
                continue
            config[key] = value

    def command_modifyGameConfig(self, args):
        game_config_path = self.getLocalPath('Pymin/Nimin_Prefs.toml')
        if not game_config_path.exists():
            raise Exception('Game config does not exist.')
        with open(game_config_path, 'rb') as f:
            gameconf = TOML.readFile(f)
        if len(args):
            for variable, raw_value in (i.split('=') for i in args):
                section, key = variable.split('.')
                if section not in gameconf or key not in gameconf[section]:
                    print(f'Warning: {section}.{key} does not exist.')
                    continue
                try:
                    value = Args.Parse(raw_value, type(gameconf[section][key]))
                except Exception:
                    print(f'Warning: Could not parse {section}.{key}. Skipping')
                    continue
                gameconf[section][key] = value
            TOML.write(game_config_path, gameconf)
        else:
            with StringIO() as text:
                for k1, v1 in gameconf.items():
                    text.write(f'[{k1}]\n')
                    for k2, v2 in v1.items():
                        text.write(f'{k2}: {v2}\n')
                    text.write('\n')
                print(text.getvalue())
        exit()

    def command_create(self, args):
        if self.path.exists() and '--overwrite' not in args:
            raise Exception('"install" can not be used in an existing directory. Did you mean "update"?')
        self.create()

    def command_update(self, args):
        doPythonUpdate = False
        # TODO: Remove config['isDevEnv'] check once this is no longer experimental
        if config['isDevEnv'] and platform.python_version().split('.')[:2] != config['pyInstalledVersion'].split('.')[:2] and platform.system() != 'Windows':
            answer = input('(Experimental) Python major version has changed. Would you like to switch this virtual environment to the new one? (y/N)')
            doPythonUpdate = answer.lower() == 'y'
        if doPythonUpdate:
            self.updatePythonVersion()
        else:
            self.downloadAndInstallGameZip()

    def command_runGame(self, args):
        self.runWithPython(self.getLocalPath('Pymin/Pymin.py'), *args)

    def command_runConverter(self, args):
        self.runWithPython(self.getLocalPath('Pymin/Pymin.py'), '--converter')

    def command_recreate(self, args):
        self.recreate('--with-config' in args, '--with-saves' in args, '--with-game-config' in args)

    def command_uv(self, args):
        if not (config['uvGlobal'] or config['uvLocal']):
            raise Exception('uv is not enabled.')
        if len(args):
            self.runWithEnv(*self.pipCommand[:-1], *args)
        else:
            self.runWithEnv(*self.pipCommand[:-1], 'help')

    def command_pip(self, args):
        if len(args):
            self.pip(*args)
        else:
            self.pip('--help')


class ConfigUtils:
    def getV1Values(venvpath):
        conf = {'cfgVersion': 1}
        if (venvpath / '.USEUV').exists():
            conf['uvGlobal'] = True
            (venvpath / '.USEUV').unlink(missing_ok=True)
        if (venvpath / '.USEUVI').exists():
            conf['uvLocal'] = True
            (venvpath / '.USEUVI').unlink(missing_ok=True)
        if (venvpath / '.DEFAULTRUN').exists():
            conf['defaultToRun'] = True
            (venvpath / '.DEFAULTRUN').unlink(missing_ok=True)
        return conf

    _V2_STRING_KEYS = ('path', 'pyInstalledVersion')
    _V2_BOOLEAN_KEYS = ('uvGlobal', 'uvLocal', 'defaultToRun', 'noSSLVerify', 'noCustomHTMLParser', 'isDevEnv')

    def getV2Values(cfgpath):
        conf = {'cfgVersion': 2}
        # Config v2
        if cfgpath.exists():
            c = configparser.ConfigParser()
            c.optionxform = str
            with open(cfgpath, 'r') as f:
                c.read_file(f)
            conf.update({key: c['Options'][key] for key in ConfigUtils._V2_STRING_KEYS if key in c['Options']})
            conf.update({key: c.getboolean('Options', key) for key in ConfigUtils._V2_BOOLEAN_KEYS if key in c['Options']})
            cfgpath.unlink(missing_ok=True)
            del c
        return conf

    _V3_KEYS = ('cfgVersion', 'path', 'pyInstalledVersion', 'uvGlobal', 'uvLocal', 'defaultToRun', 'noSSLVerify', 'noCustomHTMLParser', 'isDevEnv')

    def getV3Values(cfgpath):
        if cfgpath.exists():
            with open(cfgloc, 'rb') as f:
                raw_conf = TOML.readFile(f)
            return {key: raw_conf[key] for key in ConfigUtils._V3_KEYS if key in raw_conf}
        return {}

    def getOldConfigValues():
        conf = {}
        conf.update(ConfigUtils.getV1Values(DEFAULT_VENV_PATH))
        if (CURRENT_DIRECTORY / 'pymin.cfg').exists():
            conf.update(ConfigUtils.getV2Values(CURRENT_DIRECTORY / 'pymin.cfg'))
        elif (DEFAULT_VENV_PATH / 'pymin.cfg').exists():
            conf.update(ConfigUtils.getV2Values(DEFAULT_VENV_PATH / 'pymin.cfg'))
        return conf


cfgloc = CURRENT_DIRECTORY / 'pymin.toml'
ORIGINAL_CONFIG = None

# Default config values
config = {
    'cfgVersion': 0,
    'path': '',
    'pyInstalledVersion': None,
    'uvGlobal': False,
    'uvLocal': False,
    'defaultToRun': False,
    'noSSLVerify': False,
    'noCustomHTMLParser': False,
    'isDevEnv': False
}

# Load config V3
if (CURRENT_DIRECTORY / 'pymin.toml').exists():
    with open(cfgloc, 'rb') as f:
        ORIGINAL_CONFIG = TOML.readFile(f)
    config.update(ConfigUtils.getV3Values(cfgloc))

elif (DEFAULT_VENV_PATH / 'pymin.toml').exists():
    cfgloc = (DEFAULT_VENV_PATH / 'pymin.toml')
    with open(cfgloc, 'rb') as f:
        ORIGINAL_CONFIG = TOML.readFile(f)
    config.update(ConfigUtils.getV3Values(cfgloc))

# Load config V2
elif (CURRENT_DIRECTORY / 'pymin.cfg').exists():
    config.update(ConfigUtils.getV2Values(CURRENT_DIRECTORY / 'pymin.cfg'))

elif (DEFAULT_VENV_PATH / 'pymin.cfg').exists():
    cfgloc = (DEFAULT_VENV_PATH / 'pymin.toml')
    config.update(ConfigUtils.getV2Values(DEFAULT_VENV_PATH / 'pymin.cfg'))

# Fallback
elif DEFAULT_VENV_PATH.exists():
    cfgloc = (DEFAULT_VENV_PATH / 'pymin.toml')
    with open((DEFAULT_VENV_PATH / 'pyvenv.cfg'), 'r') as f:
        if hasattr(configparser, 'UNNAMED_SECTION'):
            UNNAMED_SECTION = configparser.UNNAMED_SECTION
            c = configparser.ConfigParser(allow_unnamed_section=True)
            c.optionxform = str
            c.read_file(f)
        else:  # Python < 3.13
            UNNAMED_SECTION = 'UNNAMED_SECTION'
            c = configparser.ConfigParser()
            c.optionxform = str
            c.read_string('[UNNAMED_SECTION]\n' + f.read())
        # uv venv
        if 'version_info' in c[UNNAMED_SECTION]:
            config['pyInstalledVersion'] = c[UNNAMED_SECTION]['version_info']
        # non-uv venv
        else:
            config['pyInstalledVersion'] = c[UNNAMED_SECTION]['version']
    config['path'] = str(DEFAULT_VENV_PATH)

    # Load config V1
    config.update(ConfigUtils.getV1Values(DEFAULT_VENV_PATH))

# no venv
else:
    config['pyInstalledVersion'] = platform.python_version()


DOCS_GENERAL_ARGS = 'General arguments:\n\t--unverified\tDisables ssl verification.\n\t--nohtmlparser\tSkips installing the custom html parser.\n\t--version\tThe release tag of the pymin version you want to install. ex: "--version <tag>" [default: latest]'
DOCS_FORWARDS_ARGS = 'Forwards all arguments.'
DOCS_NO_ARGS = 'Takes no arguments'
DOCS_PARSING_RULES = 'Custom argument parsing is used for this command. The rules are as follows:\n\t1) Do not use whitespace unless necessary.\n\t2) Escape all special characters recognised by your terminal\n\t   (ex: curly brackets in bash).\n\t3) Do not use brackets [ ] or curly brackets { } in keys, they are not parsed\n\t   correctly.\n\t4) Inline tables must be in the format {key:value,}.\n'
# TODO: update, recreate commands steps
# TODO: Warn user that uvGlobal can not be turned off once a venv is created with it because uv venv doesn't install pip
DOCS_PAGES = {
    'install':        f'Usage: <venvscript> install [args]\n\nInstalls and sets up the virtual environment for Pymin.\n\nThis command will refuse to do anything if <venvpath> is detected to be the root\ndirectory or if it already exists.\n\nSteps followed by this command:\n\t1) Create the directory <venvpath> if it does not exist\n\t2) Run the "venv" command in <venvpath>\n\t3a) If the config exists, ask the user if they want to move it into the venv.\n\t    If not moving the config, set the "path" variable to <venvpath>.\n\t3b) If the config does not exist, create one inside the venv\n\t4) Create the game directory at "<venvpath>/Pymin"\n\t5) Download the game\'s release archive\n\t6) Extract the game\'s files from the release archive\n\t7) Install the game\'s dependencies\n\n{DOCS_GENERAL_ARGS}\n\nSpecial arguement:\n\t--overwrite\tBypasses the overwrite check. This check is in place because this script manages\n\t\t\tthe entire virtual environment which can cause issues if it contains other data.\n\t\t\tUse at your own risk.',
    'update':         f'Usage: <venvscript> update [args]\n\nUpdates everything in the virtual environment.\n\nSteps followed by this command:\n\tPlaceholder\n\n{DOCS_GENERAL_ARGS}',
    'cfg':            f'Usage: <venvscript> cfg [args]\n\nSafely modifies this script\'s configuration or displays the current\nconfiguration if no arguments are passed. All configuration is stored in\npymin.toml located either in <venvpath> or in the same directory as this\nscript.\n\nArguments must be in the format "key=value".\n\n{DOCS_PARSING_RULES}\n\nThe config values and their function are as follows:\n\tcfgVersion\t\tThe version of config used.\n\n\tpath\t\t\tThe path to the virtual environment. Also referred to as <venvpath>.\n\t\t\t\tThis will be blank if the virtual environment is in the default location with\n\t\t\t\tthe config inside of it.\n\n\tpyInstalledVersion\tThe version of python used to install the venv.\n\t\t\t\tUsed for version checks.\n\n\tuvGlobal\t\tToggle to make use of a global installation of uv.\n\n\tuvLocal\t\t\tToggle to use a version of uv installed in the virtual environment.\n\n\tdefaultToRun\t\tMakes the default command "run" instead of help.\n\n\tnoSSLVerify\t\tTurns off ssl verification for downloads made directly by this script. Does not\n\t\t\t\tdo anything to uv or pip.\n\n\tnoCustomHTMLParser\tDisables the installation of the modified version of tkhtmlview.html_parser\n\t\t\t\tthat is required for Pymin\'s wiki to work. Does not delete it if it is already\n\t\t\t\tinstalled\n\n\tisDevEnv\t\tTurns on developer mode for this script. This prevents the updating of Pymin\n\t\t\t\tand as3lib.',
    'cfg-game':       f'Usage: <venvscript> cfg-game [args]\n\nDisplays and modifies the configuration for pymin. Only works on game\nversions 12+. These values are stored in <venvpath>/Pymin/nimin_prefs.toml.\nArguments must be in the format "section.key=value".\nDisplays the entire config when no arguments are passed.\n\nUnlike with the cfg command, this one can not give you a description of each\nvalue because they are external and might change.\n\n{DOCS_PARSING_RULES}',
    'migrate-config': f'Usage: <venvscript> migrate-config\n\nMigrates older versions of this script\'s config. Overwrites the current config values.\n\nAutomatically runs if the current config is missing and any of the following\nfiles exist:\n\t<venvpath>/.USEUV\n\t<venvpath>/.USEUVI\n\t<venvpath>/.DEFAULTRUN\n\t<venvpath>/pymin.cfg\n\t./pymin.cfg\n\n{DOCS_NO_ARGS}',
    'run':            f'Usage: <venvscript> run\n\nRuns the game.\nThe game must be at <venvpath>/Pymin/Pymin.py.\n\n{DOCS_FORWARDS_ARGS}',
    'conv':           f'Usage: <venvscript> conv\n\nOpens the save file converter included in the game.\nThe game must be at <venvpath>/Pymin/Pymin.py.\n\n{DOCS_NO_ARGS}',
    'recreate':       f'Usage: <venvscript> recreate [args]\n\nDeletes everything and starts anew.\n\nSteps followed by this command:\n\tPlaceholder\n\n{DOCS_GENERAL_ARGS}\n\nSpecial arguments:\n\t--with-config\t\tPreserves the config for this script (if stored in the venv)\n\t--with-saves\t\tPreserves the <venvpath>/Pymin/nimin_saves directory.\n\t--with-game-config\tPreserves the game\'s config. (only works with Pymin version 12+)',
    'uv':             f'Usage: <venvscript> uv [args]\n\nRuns uv inside of the venv.\nRunning without arguments will run "uv --help".\n\n{DOCS_FORWARDS_ARGS}',
    'pip':            f'Usage: <venvscript> pip [args]\n\nRuns pip inside of the venv.\nRunning without arguments will run "pip --help".\n\n{DOCS_FORWARDS_ARGS}',
}


def getDocumentationPage(page: str = None):
    if page is None:
        return 'Usage: <venvscript> docs [command]\n\nThis command contains simple documentation for this script.\nValid [command]s: ' + ', '.join(DOCS_PAGES.keys())
    return DOCS_PAGES.get(page, f'Page "{page}" does not exist.')


venv = VenvRunner()
if config['path'] == '':
    venv.path = DEFAULT_VENV_PATH
else:
    venv.path = Path(config['path']).resolve()
hasVenv = venv.path.exists()

# Arguement parsing logic
if len(sys.argv) < 2:
    if config['defaultToRun']:
        sys.argv.append('run')
    else:
        sys.argv.append('help')

venv.executeCommand(sys.argv[1], sys.argv[2:])

# Check if config was modified
if config['cfgVersion'] != CURRENT_CONFIG_VERSION or ORIGINAL_CONFIG != config or not cfgloc.exists():
    config['cfgVersion'] = CURRENT_CONFIG_VERSION
    TOML.write(cfgloc, config)
