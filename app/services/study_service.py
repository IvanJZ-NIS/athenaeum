from uuid import uuid4

from app.models.study_session import clock_now
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import ClassificationRepository as Labels, classifications_ready
from app.repositories.study_repositories import StudySessionRepository as Sessions, learner_transaction
from app.repositories.subject_repository import SubjectRepository
from app.services.planner_time import optional_id, parse_local, text_field
from app.services.study_timer import SessionStatus as Status, StudyTimer
from app.services.study_tokens import issue, read


class StudyService:
    @staticmethod
    def start_token(user_id, manual=False):
        return issue("manual-study" if manual else "start-study", {"user_id": user_id, "key": uuid4().hex})

    @staticmethod
    def _fields(form, *, include_reflection=True):
        return {
            "title": text_field(form.get("title"), "Study objective", 150, required=True),
            "reflection": text_field(form.get("reflection"), "Reflection", 4000) if include_reflection else "",
            "subject_id": optional_id(form.get("subject_id")), "archive_id": optional_id(form.get("archive_id")),
        }

    @staticmethod
    def _validate_associations(user_id, data, original=None):
        subject_id, archive_id = data["subject_id"], data["archive_id"]
        inferred = subject_id is None
        if original and (subject_id, archive_id) == (original["subject_id"], original["archive_id"]):
            return
        if archive_id:
            draft = ArchiveRepository.find_by_id(user_id, archive_id)
            if draft is None:
                raise ValueError("Choose one of your archives.")
            allowed = {draft.subject_id}
            if classifications_ready():
                allowed.update(item["subject_id"] for item in Labels.archives(user_id, [archive_id]).get(archive_id, [])
                               if not item["is_archived"])
            if subject_id is not None and subject_id not in allowed:
                raise ValueError("The selected archive must include that classification.")
            subject_id = subject_id or draft.subject_id
        if subject_id:
            subject = SubjectRepository.find_by_id(user_id, subject_id, for_update=True)
            if subject is not None and subject.is_archived and inferred and archive_id:
                subject_id = None
            elif subject is None or subject.is_archived:
                raise ValueError("Choose one of your active subjects.")
        if archive_id:
            archive = ArchiveRepository.lock(user_id, archive_id)
            if not archive or archive["is_archived"] or archive["subject_id"] != draft.subject_id:
                raise ValueError("Choose an active archive with the selected classification.")
            if subject_id not in (None, archive["subject_id"]) and not any(
                item["subject_id"] == subject_id and not item["is_archived"]
                for item in Labels.archives(user_id, [archive_id], lock=True).get(archive_id, [])
            ):
                raise ValueError("The selected archive must include that classification.")
        data["subject_id"] = subject_id

    @classmethod
    def create(cls, user_id, form, *, zone=None, manual=False, archive_id=None):
        key = read("manual-study" if manual else "start-study", form.get("submission", ""), user_id)["key"]
        data = cls._fields(form, include_reflection=manual)
        if archive_id is not None:
            data["archive_id"] = archive_id
        with learner_transaction(user_id):
            prior = Sessions.by_submission(user_id, key)
            if prior:
                return prior["session_id"]
            cls._validate_associations(user_id, data)
            now = clock_now()
            if manual:
                start, end = cls._manual_range(user_id, form, zone, now)
            else:
                if Sessions.current(user_id):
                    raise ValueError("Finish or cancel your existing timer before starting another.")
                start, end = now, None
            session_id = Sessions.add(user_id, data | {
                "entry_type": "Manual" if manual else "Timer", "status": Status.COMPLETED.value if manual else Status.RUNNING.value,
                "started_at": start, "ended_at": end, "active_seconds": StudyTimer.calculate_duration(start, end) if end else 0,
                "submission_key": key,
            })
            Sessions.add_segment(session_id, start, end)
            if classifications_ready():
                label_ids = set()
                if data["archive_id"] is not None:
                    attached = Labels.archives(user_id, [data["archive_id"]], lock=True).get(data["archive_id"], [])
                    label_ids = {item["subject_id"] for item in attached if not item["is_archived"]}
                    if form.get("choose_labels") == "yes":
                        chosen = {optional_id(raw) for raw in form.getlist("label_id")}
                        if not chosen <= label_ids:
                            raise ValueError("Choose classifications from this archive.")
                        label_ids = chosen
                if data["subject_id"] is not None:
                    label_ids.add(data["subject_id"])
                Labels.snapshot(user_id, session_id, label_ids)
            return session_id

    @staticmethod
    def _manual_range(user_id, form, zone, now, *, exclude=0):
        if form.get("timezone") != zone.key:
            raise ValueError("Your timezone changed. Open the form again.")
        start, end = (parse_local(form.get(field), zone) for field in ("started_at", "ended_at"))
        if end <= start or end > now:
            raise ValueError("Finish must follow start and must be in the past or present.")
        if Sessions.overlaps(user_id, start, end, exclude):
            raise ValueError("Those times overlap another recorded study segment.")
        return start, end

    @staticmethod
    def _current_revision(row, revision):
        if row is None or row["revision"] != revision:
            raise ValueError("This form is out of date. Refresh to see the current session.")

    @classmethod
    def transition(cls, user_id, session_id, revision, target):
        with learner_transaction(user_id):
            session = Sessions.lock(user_id, session_id)
            cls._current_revision(session, revision)
            target = StudyTimer.validate_transition(session["status"], target)
            segments = Sessions.segments(user_id, session_id)
            last = segments[-1] if segments else None
            running = session["status"] == Status.RUNNING
            if last is None or running != (last["ended_at"] is None):
                raise ValueError("The saved timer has inconsistent segments.")
            now = clock_now()
            if now < (last["ended_at"] or last["started_at"]):
                raise ValueError("The server clock moved backwards. Try again shortly.")
            if running:
                Sessions.update_segment(last["segment_id"], last["started_at"], now)
                last["ended_at"] = now
            if target == Status.RUNNING:
                Sessions.add_segment(session_id, now)
            total = Sessions.total(segments)
            end = now if target in (Status.COMPLETED, Status.CANCELLED) else None
            Sessions.update_state(user_id, session_id, target.value, end, total, session["reflection"])
            return target

    @classmethod
    def save_reflection(cls, user_id, session_id, revision, reflection):
        reflection = text_field(reflection, "Reflection", 4000)
        with learner_transaction(user_id):
            row = Sessions.lock(user_id, session_id)
            cls._current_revision(row, revision)
            if row["status"] != Status.COMPLETED:
                raise ValueError("Finish the session before reflecting on it.")
            Sessions.update_state(user_id, session_id, row["status"], row["ended_at"], row["active_seconds"], reflection)

    @classmethod
    def correct(cls, user_id, session_id, revision, form, zone):
        data = cls._fields(form)
        with learner_transaction(user_id):
            row = Sessions.lock(user_id, session_id)
            cls._current_revision(row, revision)
            if row["status"] != Status.COMPLETED:
                raise ValueError("Only completed records can be corrected.")
            cls._validate_associations(user_id, data, row)
            segments = Sessions.segments(user_id, session_id)
            if not segments or any(segment["ended_at"] is None for segment in segments):
                raise ValueError("The saved session has inconsistent segments.")
            start, end = row["started_at"], row["ended_at"]
            last = segments[-1]
            if row["entry_type"] == "Manual":
                start, end = cls._manual_range(user_id, form, zone, clock_now(), exclude=session_id)
                last.update(started_at=start, ended_at=end)
            elif form.get("trim_at"):
                if form.get("timezone") != zone.key:
                    raise ValueError("Your timezone changed. Open the form again.")
                end = parse_local(form.get("trim_at"), zone)
                if not last["started_at"] <= end <= last["ended_at"]:
                    raise ValueError("Choose a new finish within the final active segment.")
                last["ended_at"] = end
            if row["entry_type"] == "Manual" or form.get("trim_at"):
                Sessions.update_segment(last["segment_id"], last["started_at"], last["ended_at"])
            Sessions.update_completed(user_id, session_id, data | {
                "started_at": start, "ended_at": end, "active_seconds": Sessions.total(segments),
            })

    @classmethod
    def delete(cls, user_id, session_id, revision):
        with learner_transaction(user_id):
            row = Sessions.lock(user_id, session_id)
            cls._current_revision(row, revision)
            if row["status"] != Status.COMPLETED:
                raise ValueError("Only completed records can be deleted.")
            Sessions.delete_completed(user_id, session_id)
