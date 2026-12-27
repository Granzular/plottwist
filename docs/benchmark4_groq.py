import numpy as np
from scipy import signal
import matplotlib.pyplot as plt

# 1. Simulation Parameters
np.random.seed(42)  # MATLAB rng(42,'twister')
fs = 2000.0
T = 2.0
t = np.arange(0, T, 1/fs)  # 0:1/fs:T-1/fs
N = len(t)

# Signal components
f_signal = 50.0
f_noise1 = 300.0
f_noise2 = 650.0

# Composite input signal
x_signal = np.sin(2*np.pi*f_signal*t)
x_noise1 = 0.6*np.sin(2*np.pi*f_noise1*t)
x_noise2 = 0.4*np.sin(2*np.pi*f_noise2*t)
noise = 0.25*np.random.randn(*t.shape)

x = x_signal + x_noise1 + x_noise2 + noise

# 2. Analogue Butterworth Filter Design
filter_order = 5
fc = 120.0

# Prewarp the digital cutoff frequency
Omega_c = 2*fs*np.tan(np.pi*fc/fs)

# Design analogue Butterworth low-pass filter (analog=True expects rad/s)
ba, aa = signal.butter(filter_order, Omega_c, btype='low', analog=True)

# 3. Bilinear Transformation
bz, az = signal.bilinear(ba, aa, fs=fs)

# Direct digital Butterworth filter for comparison
b_ref, a_ref = signal.butter(filter_order, fc/(fs/2), btype='low', analog=False)

# Compare filter coefficients
coefficient_error_b = np.max(np.abs(bz - b_ref))
coefficient_error_a = np.max(np.abs(az - a_ref))

print('\n===== FILTER COEFFICIENT COMPARISON =====')
print(f'Maximum numerator coefficient error: {coefficient_error_b:.12e}')
print(f'Maximum denominator coefficient error: {coefficient_error_a:.12e}')

# 4. Pole-Zero Analysis and Stability
z, p, k = signal.tf2zpk(bz, az)

print('\n===== POLE-ZERO ANALYSIS =====')
print(f'Number of zeros: {len(z)}')
print(f'Number of poles: {len(p)}')
print(f'Filter gain: {k:.8f}')

pole_magnitudes = np.abs(p)
is_stable = np.all(pole_magnitudes < 1)
print(f'Maximum pole magnitude: {np.max(pole_magnitudes):.8f}')
print(f'Filter stability: {is_stable}')

# 5. Filter the Input Signal
y = signal.lfilter(bz, az, x)

# 6. Frequency Response
f, H = signal.freqz(bz, az, worN=2048, fs=fs)

magnitude_db = 20*np.log10(np.abs(H) + np.finfo(float).eps)
phase_response = np.unwrap(np.angle(H))

# 7. Impulse Response
impulse = np.zeros(64)
impulse[0] = 1.0
impulse_response = signal.lfilter(bz, az, impulse)
impulse_samples = np.arange(0, 64)

# 8. Single-Sided FFT Analysis
nfft = 2**int(np.ceil(np.log2(N)))
X = np.fft.fft(x, n=nfft)
Y = np.fft.fft(y, n=nfft)

P2_x = np.abs(X)/N
P2_y = np.abs(Y)/N

P1_x = P2_x[:nfft//2+1]
P1_y = P2_y[:nfft//2+1]

P1_x[1:-1] *= 2
P1_y[1:-1] *= 2

f_fft = fs*np.arange(0, nfft//2+1)/nfft

# 9. Plot 1: Input and Filtered Output
fig1 = plt.figure(num='Time-Domain Filtering')
plt.subplot(2,1,1)
plt.plot(t, x, 'b')
plt.grid(True)
plt.title('Original Noisy Input Signal')
plt.xlabel('Time (s)')
plt.ylabel('Amplitude')

plt.subplot(2,1,2)
plt.plot(t, y, 'r')
plt.grid(True)
plt.title('Filtered Output Signal')
plt.xlabel('Time (s)')
plt.ylabel('Amplitude')
fig1.tight_layout()

# 10. Plot 2: Magnitude and Phase Response
fig2 = plt.figure(num='Frequency Response')
plt.subplot(2,1,1)
plt.plot(f, magnitude_db, 'b', linewidth=1.2)
plt.grid(True)
plt.title('Butterworth Magnitude Response')
plt.xlabel('Frequency (Hz)')
plt.ylabel('Magnitude (dB)')
plt.axvline(fc, color='r', linestyle='--', label='Cutoff Frequency')
plt.legend()

plt.subplot(2,1,2)
plt.plot(f, phase_response, 'm', linewidth=1.2)
plt.grid(True)
plt.title('Butterworth Phase Response')
plt.xlabel('Frequency (Hz)')
plt.ylabel('Phase (radians)')
fig2.tight_layout()

# 11. Plot 3: Pole-Zero Plot
fig3 = plt.figure(num='Pole-Zero Plot')
ax3 = fig3.gca()
ax3.plot(np.real(z), np.imag(z), 'o', label='Zeros')
ax3.plot(np.real(p), np.imag(p), 'x', label='Poles')
theta = np.linspace(0, 2*np.pi, 400)
ax3.plot(np.cos(theta), np.sin(theta), 'k--')
ax3.set_aspect('equal', adjustable='datalim')
ax3.grid(True)
ax3.set_xlabel('Real')
ax3.set_ylabel('Imag')
ax3.set_title('Digital Butterworth Filter Pole-Zero Plot')
ax3.legend()
fig3.tight_layout()

# 12. Plot 4: Impulse Response
fig4 = plt.figure(num='Impulse Response')
plt.stem(impulse_samples, impulse_response)
plt.grid(True)
plt.title('Digital Filter Impulse Response')
plt.xlabel('Sample Number')
plt.ylabel('Amplitude')
fig4.tight_layout()

# 13. Plot 5: Input and Output Frequency Spectrum
fig5 = plt.figure(num='Frequency Spectrum')
plt.subplot(2,1,1)
plt.plot(f_fft, P1_x, 'b')
plt.grid(True)
plt.title('Input Signal Single-Sided Amplitude Spectrum')
plt.xlabel('Frequency (Hz)')
plt.ylabel('Amplitude')
plt.xlim([0, fs/2])

plt.subplot(2,1,2)
plt.plot(f_fft, P1_y, 'r')
plt.grid(True)
plt.title('Filtered Signal Single-Sided Amplitude Spectrum')
plt.xlabel('Frequency (Hz)')
plt.ylabel('Amplitude')
plt.xlim([0, fs/2])
fig5.tight_layout()

# 14. Final Summary
print('\n===== SIMULATION SUMMARY =====')
print(f'Sampling frequency: {int(fs)} Hz')
print(f'Filter order: {filter_order}')
print(f'Cutoff frequency: {int(fc)} Hz')
print(f'Desired signal frequency: {int(f_signal)} Hz')
print(f'Interference frequencies: {int(f_noise1)} Hz and {int(f_noise2)} Hz')
print('Number of generated figures: 5')
if is_stable:
    print('Result: The designed digital filter is stable.')
else:
    print('Result: The designed digital filter is unstable.')
