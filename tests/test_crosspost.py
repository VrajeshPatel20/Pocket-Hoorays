import copy
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
import os
import tempfile
from src import crosspost as c
from src.common import Veto, write_json

class CrosspostTests(unittest.TestCase):
    def setUp(self): self.m=c.manifest_for('career-pilot')
    def test_manifest(self): self.assertTrue(c.validate_manifest(self.m)['ai_generated'])
    def test_approval(self):
        m=copy.deepcopy(self.m); m['approved']=False
        with self.assertRaises(Veto): c.validate_manifest(m)
    def test_missing_ai_disclosure(self):
        m=copy.deepcopy(self.m); m['youtube_description']='Follow @pockethooray'
        with self.assertRaises(Veto): c.validate_manifest(m)
    def test_missing_cta(self):
        m=copy.deepcopy(self.m); m['youtube_comment']='Elsewhere'
        with self.assertRaises(Veto): c.validate_manifest(m)
    def test_public_gate_before_network(self):
        with patch.dict(os.environ,{'YOUTUBE_UPLOAD_ENABLED':'true','CROSSPOST_ENABLED':'true','YOUTUBE_PUBLIC_APPROVED':'false'}), patch.object(c,'YouTube') as yt:
            with self.assertRaises(Veto): c.run('both','career-pilot')
            yt.assert_not_called()
    def test_youtube_status_disclosure(self):
        self.assertEqual(c.YouTube.status('private'), {'privacyStatus':'private','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True})
    def test_private_upload_no_public_call(self):
        yt=Mock(); yt.upload_private.return_value='abcDEF12345'; yt.video_status.return_value={'privacyStatus':'private'}
        s=Mock(); s.data={'youtube':{}}
        c.youtube_publish(yt,Path('x'),self.m,s,False)
        yt.publish.assert_not_called(); yt.comment.assert_not_called()
        self.assertEqual(s.checkpoint.call_args_list[0].kwargs['status'],'upload_pending')
        self.assertEqual(s.checkpoint.call_args_list[1].kwargs['status'],'uploaded_private')
    def test_existing_youtube_upload_not_duplicated(self):
        yt=Mock(); yt.video_status.return_value={'privacyStatus':'private'}
        s=Mock(); s.data={'youtube':{'status':'uploaded_private','video_id':'abcDEF12345'}}
        c.youtube_publish(yt,Path('x'),self.m,s,False)
        yt.upload_private.assert_not_called()
    def test_pending_never_retry(self):
        yt=Mock(); s=Mock(); s.data={'youtube':{'status':'upload_pending'}}
        with self.assertRaises(Veto): c.youtube_publish(yt,Path('x'),self.m,s,False)
        yt.upload_private.assert_not_called()
    def test_instagram_duplicate_skip(self):
        ig=Mock(); transfer=Mock(); s=Mock(); s.data={'instagram':{'status':'published','media_id':'42'}}
        c.instagram_publish(ig,transfer,Path('x'),self.m,s); transfer.upload.assert_not_called(); ig.publish.assert_not_called()
    def test_legacy_receipt_migrated(self):
        here=Path.cwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                write_json(Path('state/approved-career-reel.json'),{'sha256':self.m['sha256'],'status':'published','media_id':'42'})
                s=c.State(self.m['sha256'],push=False)
                self.assertEqual(s.data['instagram']['media_id'],'42')
            finally: os.chdir(here)
    def test_identity_mismatch(self):
        yt=object.__new__(c.YouTube); yt.handle='pockethooray'; yt.req=Mock(return_value={'items':[{'id':'UC'+'x'*22,'snippet':{'customUrl':'@personal'}}]})
        with self.assertRaises(Veto): yt.check()

if __name__=='__main__': unittest.main()
