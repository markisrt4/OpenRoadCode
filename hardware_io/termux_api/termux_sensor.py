"""! @brief Translate platform vectors to the existing hardware contract."""

from forge_platform.android.termux.sensor import TermuxSensorClient as PlatformSensorClient

from hardware_io.imu import Vector3


class TermuxSensorClient(PlatformSensorClient):
    """! @brief Keep ORC vector identity for existing consumers."""

    def read_vector(self, sensor_name: str) -> Vector3:
        sample = super().read_vector(sensor_name)
        return Vector3(sample.x, sample.y, sample.z)
