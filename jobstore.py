from __future__ import absolute_import
import pickle
import os

from apscheduler.jobstores.base import BaseJobStore, JobLookupError, ConflictingIdError
from apscheduler.util import datetime_to_utc_timestamp
from apscheduler.job import Job


class LocalJobStore(BaseJobStore):
    """
    Stores jobs in a local file.

    Plugin alias: ``local``
    """

    def __init__(self, filename="jobstore.db", pickle_protocol=pickle.HIGHEST_PROTOCOL):
        super(LocalJobStore, self).__init__()
        self.filename = filename
        self.pickle_protocol = pickle_protocol

        # list of (job, timestamp), sorted by next_run_time and job id (ascending)
        self._jobs = []
        self._jobs_index = {}  # id -> (job, timestamp) lookup table

        jobs = self._load_jobs()
        if jobs is not None:
            self._jobs = jobs
            self._jobs_index = {job.id: (job, ts) for job, ts in jobs}

    def lookup_job(self, job_id):
        return self._jobs_index.get(job_id, (None, None))[0]

    def get_due_jobs(self, now):
        now_timestamp = datetime_to_utc_timestamp(now)
        pending = []
        for job, timestamp in self._jobs:
            if timestamp is None or timestamp > now_timestamp:
                break
            pending.append(job)

        return pending

    def get_next_run_time(self):
        return self._jobs[0][0].next_run_time if self._jobs else None

    def get_all_jobs(self):
        return [j[0] for j in self._jobs]

    def add_job(self, job):
        if job.id in self._jobs_index:
            raise ConflictingIdError(job.id)

        timestamp = datetime_to_utc_timestamp(job.next_run_time)
        index = self._get_job_index(timestamp, job.id)
        self._jobs.insert(index, (job, timestamp))
        self._jobs_index[job.id] = (job, timestamp)
        self._save_jobs()

    def update_job(self, job):
        old_job, old_timestamp = self._jobs_index.get(job.id, (None, None))
        if old_job is None:
            raise JobLookupError(job.id)

        # If the next run time has not changed, simply replace the job in its present index.
        # Otherwise, reinsert the job to the list to preserve the ordering.
        old_index = self._get_job_index(old_timestamp, old_job.id)
        new_timestamp = datetime_to_utc_timestamp(job.next_run_time)
        if old_timestamp == new_timestamp:
            self._jobs[old_index] = (job, new_timestamp)
        else:
            del self._jobs[old_index]
            new_index = self._get_job_index(new_timestamp, job.id)
            self._jobs.insert(new_index, (job, new_timestamp))

        self._jobs_index[old_job.id] = (job, new_timestamp)
        self._save_jobs()

    def remove_job(self, job_id):
        job, timestamp = self._jobs_index.get(job_id, (None, None))
        if job is None:
            raise JobLookupError(job_id)

        index = self._get_job_index(timestamp, job_id)
        del self._jobs[index]
        del self._jobs_index[job.id]
        self._save_jobs()

    def remove_all_jobs(self):
        self._jobs = []
        self._jobs_index = {}
        self._save_jobs()

    def shutdown(self):
        pass

    def _save_jobs(self):
        serialized_jobs = []
        for job, ts in self._jobs:
            serialized_jobs.append(pickle.dumps(job.__getstate__(), pickle.HIGHEST_PROTOCOL))
        with open(self.filename, "wb") as file:
            pickle.dump(serialized_jobs, file, self.pickle_protocol)

    def _load_jobs(self):
        jobs = []
        if not os.path.exists(self.filename) or not os.path.isfile(self.filename):
            return None
        with open(self.filename, "rb") as file:
            serialized_jobs = pickle.load(file)
        for job_state in serialized_jobs:
            job = self._reconstitute_job(job_state)
            jobs.append((job, datetime_to_utc_timestamp(job.next_run_time)))
        return jobs

    def _reconstitute_job(self, job_state):
        job_state = pickle.loads(job_state)
        job_state['jobstore'] = self
        job = Job.__new__(Job)
        job.__setstate__(job_state)
        job._scheduler = self._scheduler
        job._jobstore_alias = self._alias
        return job

    def _get_job_index(self, timestamp, job_id):
        """
        Returns the index of the given job, or if it's not found, the index where the job should be
        inserted based on the given timestamp.

        :type timestamp: int
        :type job_id: str

        """
        lo, hi = 0, len(self._jobs)
        timestamp = float('inf') if timestamp is None else timestamp
        while lo < hi:
            mid = (lo + hi) // 2
            mid_job, mid_timestamp = self._jobs[mid]
            mid_timestamp = float('inf') if mid_timestamp is None else mid_timestamp
            if mid_timestamp > timestamp:
                hi = mid
            elif mid_timestamp < timestamp:
                lo = mid + 1
            elif mid_job.id > job_id:
                hi = mid
            elif mid_job.id < job_id:
                lo = mid + 1
            else:
                return mid

        return lo
