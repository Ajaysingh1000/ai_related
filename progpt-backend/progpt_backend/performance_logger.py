import logging
from datetime import datetime
import pytz


class PerformanceLogger:
    def __init__(self):
        self.checkpoints = []
        self.logger = logging.getLogger('performance')

    def log(self, checkpoint_id, msg, get_time=True):
        ist = pytz.timezone('Asia/Kolkata')
        current_time = datetime.now(ist).strftime('%H:%M:%S.%f')[:-3]

        checkpoint_data = {'id': checkpoint_id, 'msg': msg, 'time': current_time, 'timestamp': datetime.now(ist)}

        self.checkpoints.append(checkpoint_data)
        print(f"Checkpoint {checkpoint_id}: {msg} at {current_time}")

    def generate_matrix_report(self):
        if len(self.checkpoints) < 2:
            return "Not enough checkpoints for matrix report"

        report = "\n=== PERFORMANCE MATRIX REPORT ===\n"

        # Create checkpoint lookup
        checkpoint_map = {cp['id']: cp for cp in self.checkpoints}

        # Define specific pairs to report with custom names
        pairs = [((2, 1), "pre offset"), ((5, 4), "post offset"), ((14, 13), "query handler"), ((9, 6), "retriever"), ((12, 10), "generator"), ((21, 20), "query enhancer:: llm query ")]

        for (curr_id, prev_id), name in pairs:
            if curr_id in checkpoint_map and prev_id in checkpoint_map:
                curr_checkpoint = checkpoint_map[curr_id]
                prev_checkpoint = checkpoint_map[prev_id]

                time_diff = (curr_checkpoint['timestamp'] - prev_checkpoint['timestamp']).total_seconds()

                report += f"({curr_id}-{prev_id}): {time_diff:.3f}s - {name}\n"

        if 1 in checkpoint_map and len(self.checkpoints) > 0:
            total_time = (self.checkpoints[-1]['timestamp'] - checkpoint_map[1]['timestamp']).total_seconds()
            report += f"\nTotal execution time: {total_time:.3f}s"

        return report


# Global instance
perf_logger = PerformanceLogger()


def log(checkpoint_id, data, time_flag=None):
    msg = data.get('msg', '') if isinstance(data, dict) else str(data)
    perf_logger.log(checkpoint_id, msg)


def get_matrix_report():
    return perf_logger.generate_matrix_report()
