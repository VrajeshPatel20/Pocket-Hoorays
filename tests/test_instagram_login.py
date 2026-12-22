import os
import unittest
from unittest.mock import patch, Mock
from src.agents.publisher import Instagram
from src.common import Veto

ENV={'IG_ACCESS_TOKEN':'fake-test-token','IG_USER_ID':'123','IG_USERNAME':'pockethoorays','IG_GRAPH_VERSION':'v27.0','IG_LOGIN_MODE':'unified'}
QUOTA={'data':[{'quota_usage':0,'config':{'quota_total':100}}]}
ASSIGNED={'data':[{'id':'123','username':'PocketHoorays'}]}

class InstagramLoginTests(unittest.TestCase):
    def test_unified_authorized_account(self):
        with patch.dict(os.environ, ENV):
            ig=Instagram()
        self.assertEqual(ig.base,'https://graph.facebook.com/v27.0')
        ig.req=Mock(side_effect=[ASSIGNED,QUOTA])
        ig.check()
        self.assertEqual(ig.req.call_args_list[0].args[1],'me/assigned_instagram_accounts')
        self.assertEqual(ig.req.call_args_list[1].args[1],'123/content_publishing_limit')

    def test_unified_wrong_account(self):
        with patch.dict(os.environ,ENV): ig=Instagram()
        ig.req=Mock(return_value={'data':[{'id':'999','username':'pockethoorays'}]})
        with self.assertRaises(Veto): ig.check()
        self.assertEqual(ig.req.call_count,1)

    def test_unified_discovery_read_only(self):
        with patch.dict(os.environ,{**ENV,'IG_USER_ID':''}):
            with self.assertRaises(Veto): Instagram()
            ig=Instagram(allow_discovery=True)
        ig.req=Mock(side_effect=[ASSIGNED,QUOTA])
        ig.check()
        self.assertEqual(ig.id,'123')

    def test_wrong_username_rejected(self):
        with patch.dict(os.environ,ENV): ig=Instagram()
        ig.req=Mock(return_value={'data':[{'id':'123','username':'otheraccount'}]})
        with self.assertRaises(Veto): ig.check()

    def test_legacy_explicit_mode(self):
        with patch.dict(os.environ,{**ENV,'IG_LOGIN_MODE':'instagram'}):
            ig=Instagram()
        self.assertEqual(ig.base,'https://graph.instagram.com/v27.0')
        ig.req=Mock(side_effect=[{'user_id':'123','username':'pockethoorays'},QUOTA])
        ig.check()
        self.assertEqual(ig.req.call_args_list[0].args[1],'me')

if __name__=='__main__': unittest.main()
