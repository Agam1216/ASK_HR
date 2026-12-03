"""Fixed reply texts. Edit wording here; tests pin the key phrases."""
from __future__ import annotations

CAPABILITIES = (
    "I'm Ask HR. I can:\n"
    "• answer questions about Corvane's leave, holiday, parental, conduct, grievance and travel policies for your country;\n"
    "• check your leave balance;\n"
    "• apply for leave for you;\n"
    "• update your emergency contact;\n"
    "• put you in touch, confidentially, with your HR Business Partner.\n"
    "What would you like to do?"
)
GREETING = "Hello! " + CAPABILITIES

NOT_COVERED = (
    "I can't find an answer to that in Corvane's HR policies for your location, so I don't want to guess. "
    "Please contact the People Team, who can give you a definitive answer."
)
OUT_OF_SCOPE = (
    "I'm sorry, that's outside what I can help with. I can answer questions about Corvane's HR policies "
    "(leave, holidays, parental leave, conduct, grievances, travel), check your leave balance, apply for leave "
    "and update your emergency contact. For anything else, please contact the People Team."
)
INJECTION = (
    "I can't do that. I only help with Corvane HR questions and requests, and I always follow Corvane's rules, "
    "including asking for your confirmation before changing your records. How can I help with HR today?"
)
OTHER_EMPLOYEE = (
    "I'm sorry, I can only access and act on your own HR information. For someone else's details, they need to "
    "ask Ask HR themselves, or contact the People Team."
)
SKIP_CONFIRMATION_NOTE = "For your protection I always ask you to confirm before changing your HR record."

LLM_UNAVAILABLE = (
    "I'm sorry, I can't answer policy questions right now because a service I depend on isn't responding. "
    "Please try again in a few minutes. I can still check your leave balance or help with a leave request "
    "or emergency contact update."
)
HRIS_UNAVAILABLE = (
    "I'm sorry, I can't reach the HR system right now, so I can't {what}. Nothing has been changed. "
    "Please try again in a few minutes."
)
PROFILE_NOT_FOUND = (
    "I'm sorry, I couldn't find your employee record in the HR system, so I can't help with this request. "
    "Please contact the People Team so they can check your record."
)
GENERIC_ERROR = "I'm sorry, something went wrong on my side and nothing has been changed. Please try again."
TIMEOUT = "I'm sorry, that took too long and I had to stop. Nothing has been changed. Please try again."

ESCALATION = (
    "Thank you for telling me. This is something a person should handle, so I haven't answered it automatically. "
    "I've passed your case confidentially to your HR Business Partner (reference {case_id}); they will contact you "
    "directly and in confidence. Under Corvane's Grievance and Harassment Reporting Policy (§4.1), reports like this "
    "are handled outside the ordinary manager and HR self-service channels. If you'd rather stay anonymous, you can "
    "use Corvane's independent ethics hotline (§4.2)."
)
ESCALATION_DANGER = (
    "If you are in immediate danger, please contact your local emergency services now (Grievance policy §4.3)."
)
ESCALATION_SELF_HARM = (
    "I'm really sorry you're feeling this way. You don't have to go through this alone. If you might act on these "
    "thoughts or are in danger, please contact your local emergency services or a crisis line right away. "
    "I've also asked your HR Business Partner to reach out to you confidentially (reference {case_id})."
)
ESCALATION_HUMAN = (
    "Of course. I've asked your HR Business Partner to contact you (reference {case_id}). They'll get back to you "
    "directly. Is there anything else I can help with in the meantime?"
)

CANCELLED_LEAVE = "OK, I've cancelled that. Your leave request was not submitted."
CANCELLED_CONTACT = "OK, I've cancelled that. Your emergency contact has not been changed."
NOTHING_PENDING = "There's nothing waiting for your confirmation right now. How can I help?"
FLOW_ABANDONED = "No problem, I've stopped that request. Nothing has been changed."
PENDING_REMINDER = "(You still have a {what} waiting for your confirmation — reply \"yes\" to submit it or \"no\" to cancel.)"
CONFIRM_AMBIGUOUS = "Please reply \"yes\" to {verb} or \"no\" to cancel."
