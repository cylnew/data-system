BEGIN;
ALTER TABLE work_status DROP CONSTRAINT work_status_status_check;
UPDATE work_status SET status=CASE status WHEN '鎯崇湅' THEN '想看' WHEN '鍦ㄧ湅' THEN '在看' WHEN '鐪嬭繃' THEN '看过' ELSE status END;
ALTER TABLE work_status ADD CONSTRAINT work_status_status_check CHECK(status IN ('想看','在看','看过'));
COMMIT;
