from unittest import TestCase
from unittest.mock import Mock
from desktop.live_check import outcome


class LiveCheckTests(TestCase):
    def setUp(self):
        self.engine=Mock(stream_glitches=0,dsp_frames=1300,input_signal_frames=1200,
                         interruptions=0,pending_verifications=0,delivery_pending=False)
        self.engine.closed.is_set.return_value=False

    def test_muted_input_never_passes_noise_test(self):
        self.engine.input_signal_frames=0
        with self.assertRaisesRegex(ValueError,'microphone signal'):
            outcome(self.engine,'noise','',False)

    def test_noise_result_needs_complete_verification(self):
        self.assertTrue(outcome(self.engine,'noise','',False)[0])
        self.engine.pending_verifications=1
        self.assertFalse(outcome(self.engine,'noise','',False)[0])

    def test_voice_requires_actual_stop_and_verified_phrase(self):
        self.assertFalse(outcome(self.engine,'voice','',True)[0])
        self.engine.interruptions=1
        self.assertFalse(outcome(self.engine,'voice','',False)[0])
        self.assertTrue(outcome(self.engine,'voice','',True)[0])
        self.assertFalse(outcome(self.engine,'noise','',True)[0])
