"""Apply the preset storage change to the original source shipped in each release."""
def patch_source(source):
    def replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f'Expected one occurrence of {old!r}')
        source = source.replace(old, new)
    replace('import json\n', 'import json\nfrom preset_files import change_file, load_files\n')
    replace("self.config.get('presets')", "load_files(SETTINGS.parent / 'prompts', '.txt')")
    replace("self.config.get('processing_presets')", "load_files(SETTINGS.parent / 'presets', '.json')")
    replace('presets=self.custom,', '')
    source = source.replace('prompt_draft=self.draft, \n', 'prompt_draft=self.draft,\n')
    replace('                    processing_presets=self.processing_presets,\n', '')
    replace('    def save_preset(self):', '''    def change_preset_file(self, folder, suffix, name, value, entries):
        try:
            change_file(SETTINGS.parent / folder, suffix, name, value, existing=name in entries)
        except OSError as exc:
            self.status.set_message('Einstellungen konnten nicht gespeichert werden: {0}', exc)
            return False
        return True

    def save_preset(self):''')
    for line, call in [
        ('        self.custom[name] = value', "'prompts', '.txt', name, value, self.custom"),
        ('        self.processing_presets[name] = preset', "'presets', '.json', name, preset, self.processing_presets"),
        ('            del self.processing_presets[name]', "'presets', '.json', name, None, self.processing_presets"),
    ]:
        indent = line[:len(line) - len(line.lstrip())]
        replace(line, f'{indent}if not self.change_preset_file({call}):\n{indent}    return\n{line}')
    compile(source, 'app.py', 'exec')
    return source
