import os,sys,unittest
import _isolate
from unittest import mock
try:
    import keyring
    from keyring.backends import SecretService,fail
except ImportError:keyring=None
from Cores.Services import ext_agents_service as ext
@unittest.skipIf(keyring is None,"the keyring package is not installed")
class LinuxKeyringBackendTest(unittest.TestCase):
    def setUp(self):
        self.saved=keyring.get_keyring
        ext._linux_backend["done"]=False
    def tearDown(self):
        ext._linux_backend["done"]=False
    def pin(self,viable,environment=None):
        chosen=[]
        with mock.patch.object(sys,"platform","linux"),mock.patch.dict(os.environ,environment or {},clear=False),mock.patch.object(keyring,"set_keyring",side_effect=chosen.append),mock.patch.object(SecretService.Keyring,"priority",5 if viable else -1):
            if not environment:os.environ.pop("PYTHON_KEYRING_BACKEND",None)
            pinned=ext._pin_linux_backend()
            again=ext._pin_linux_backend()
        return pinned,again,chosen
    def test_linux_uses_secret_service_without_the_backend_search(self):
        pinned,again,chosen=self.pin(True)
        self.assertTrue(pinned);self.assertFalse(again)
        self.assertEqual(1,len(chosen));self.assertIsInstance(chosen[0],SecretService.Keyring)
    def test_no_secret_service_means_no_keyring_not_kwallet(self):
        pinned,_again,chosen=self.pin(False)
        self.assertTrue(pinned);self.assertIsInstance(chosen[0],fail.Keyring)
    def test_an_explicit_backend_choice_is_left_alone(self):
        pinned,_again,chosen=self.pin(True,{"PYTHON_KEYRING_BACKEND":"keyring.backends.SecretService.Keyring"})
        self.assertFalse(pinned);self.assertEqual([],chosen)
    def test_other_platforms_are_left_alone(self):
        with mock.patch.object(sys,"platform","win32"),mock.patch.object(keyring,"set_keyring") as setter:
            self.assertFalse(ext._pin_linux_backend())
        setter.assert_not_called()
