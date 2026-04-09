class MonitoredDict(dict):
    def __init__(self, *args, callback=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.callback = callback

    def __setitem__(self, key, value):
        old_value = self.get(key)
        super().__setitem__(key, value)
        if self.callback and old_value != value:
            self.callback(key, old_value, value)