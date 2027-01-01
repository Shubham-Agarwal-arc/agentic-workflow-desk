from src.m7_email_worker import _render_message

def test_invitation_email_escapes_role_and_encodes_token():
    subject,body,text=_render_message("invitation",{"token":"raw token&value","role":"admin<script>"},
                                      frontend_base_url="https://desk.example.test")
    assert "invited" in subject.lower()
    assert "admin&lt;script&gt;" in body
    assert "raw%20token%26value" in body
    assert "raw%20token%26value" in text

def test_ticket_email_escapes_untrusted_status():
    _,body,_=_render_message("ticket_updated",{"ticket_number":17,"status":"closed<script>"})
    assert "closed&lt;script&gt;" in body
