"""No-filesystem, no-launch app catalog for control-channel tests."""


class FakeAppCatalog:
    def list_apps(self):
        return []

    def changed_apps(self):
        return None

    def launch(self, app_id):
        return False
