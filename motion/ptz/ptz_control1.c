//install libpigpio-dev or liblgpio1 package
//gcc version 11.4.0 (Ubuntu 11.4.0-1ubuntu1~22.04.3)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pigpio.h>

// Константы для пинов GPIO
#define PAN_PIN 17      // GPIO для панорамирования
#define TILT_PIN 27     // GPIO для наклона
//#define CENTER_PIN 26   // GPIO для центрирования

// Константы для ШИМ
#define PWM_FREQUENCY 450        // Частота ШИМ (50 Гц для сервомашинок)
#define MIN_PULSE_WIDTH 500     // Минимальная ширина импульса (мкс)
#define MAX_PULSE_WIDTH 2500    // Максимальная ширина импульса (мкс)
#define NEUTRAL_PULSE 1500      // Нейтральное положение (мкс)
#define STEP_MOVE 50
// Скорость изменения ШИМ
#define STEP_SIZE 1            // Шаг изменения импульса (мкс)
#define DELAY_MS 5     // Задержка между шагами (мс)

// Файл для сохранения состояния
#define STATE_FILE "/tmp/ptz_state.txt"

// Глобальные переменные для текущего положения
int current_pan = NEUTRAL_PULSE;
int current_tilt = NEUTRAL_PULSE;

// Функция для ограничения значения в диапазоне
int clamp(int value, int min_val, int max_val) {
    if (value < min_val) return min_val;
    if (value > max_val) return max_val;
    return value;
}

// Функция для установки ШИМ на пине
void set_pwm(int pin, int pulse_width) {
    pulse_width = clamp(pulse_width, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
    gpioServo(pin, pulse_width);
}

// Функция для сохранения текущего состояния
void save_state() {
    FILE *file = fopen(STATE_FILE, "w");
    if (file) {
        fprintf(file, "%d %d\n", current_pan, current_tilt);
        fclose(file);
    }
}

// Функция для загрузки сохраненного состояния
void load_state() {
    FILE *file = fopen(STATE_FILE, "r");
    if (file) {
        if (fscanf(file, "%d %d", &current_pan, &current_tilt) == 2) {
            // Убедимся, что значения в допустимом диапазоне
            current_pan = clamp(current_pan, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
            current_tilt = clamp(current_tilt, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
        } else {
            current_pan = NEUTRAL_PULSE;
            current_tilt = NEUTRAL_PULSE;
        }
        fclose(file);
    } else {
        current_pan = NEUTRAL_PULSE;
        current_tilt = NEUTRAL_PULSE;
    }
}

// Функция для плавного перемещения к целевой позиции
void smooth_move(int target_pan, int target_tilt) {
    int pan_direction = (target_pan > current_pan) ? 1 : -1;
    int tilt_direction = (target_tilt > current_tilt) ? 1 : -1;

    while (current_pan != target_pan || current_tilt != target_tilt) {
        if (current_pan != target_pan) {
            current_pan += pan_direction * STEP_SIZE;
            // Корректируем, если перескочили цель
            if ((pan_direction > 0 && current_pan > target_pan) ||
                (pan_direction < 0 && current_pan < target_pan)) {
                current_pan = target_pan;
            }
            set_pwm(PAN_PIN, current_pan);
        }

        if (current_tilt != target_tilt) {
            current_tilt += tilt_direction * STEP_SIZE;
            // Корректируем, если перескочили цель
            if ((tilt_direction > 0 && current_tilt > target_tilt) ||
                (tilt_direction < 0 && current_tilt < target_tilt)) {
                current_tilt = target_tilt;
            }
            set_pwm(TILT_PIN, current_tilt);
        }

        gpioDelay(DELAY_MS * 1000); // Задержка в микросекундах
    }

    save_state(); // Сохраняем состояние после перемещения
}

// Функция для центрирования камеры
void center_camera() {
    printf("Центрирование камеры...\n");
    smooth_move(NEUTRAL_PULSE, NEUTRAL_PULSE);
}

// Функция для обработки команд из командной строки
void process_command_line(int argc, char *argv[]) {
    if (argc < 2) return;

    char *command = argv[1];
    int pan_move = 0;
    int tilt_move = 0;

    if (strcmp(command, "left") == 0) {
        pan_move = STEP_MOVE;
    } else if (strcmp(command, "right") == 0) {
        pan_move = -STEP_MOVE;
    } else if (strcmp(command, "up") == 0) {
        tilt_move = -STEP_MOVE;
    } else if (strcmp(command, "down") == 0) {
        tilt_move = STEP_MOVE;
    } else if (strcmp(command, "center") == 0) {
        center_camera();
        return;
    } else {
        printf("Неизвестная команда: %s\n", command);
        printf("Доступные команды: left, right, up, down, center\n");
        return;
    }

    int target_pan = clamp(current_pan + pan_move, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
    int target_tilt = clamp(current_tilt + tilt_move, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);

    smooth_move(target_pan, target_tilt);
}

// Основная функция интерактивного режима
void interactive_mode() {
    printf("PTZ Camera Control\n");
    printf("Управление: w - вверх, s - вниз, a - влево, d - вправо, c - центр, q - выход\n");
    printf("Текущее положение: Pan=%d, Tilt=%d\n", current_pan, current_tilt);

    char input;
    while (1) {
        printf("Команда: ");
        scanf(" %c", &input);

        int target_pan = current_pan;
        int target_tilt = current_tilt;

        switch (input) {
            case 'w': // Вверх
                target_tilt = clamp(current_tilt - STEP_MOVE, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
                break;
            case 's': // Вниз
                target_tilt = clamp(current_tilt + STEP_MOVE , MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
                break;
            case 'a': // Влево
                target_pan = clamp(current_pan + STEP_MOVE , MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
                break;
            case 'd': // Вправо
                target_pan = clamp(current_pan - STEP_MOVE , MIN_PULSE_WIDTH, MAX_PULSE_WIDTH);
                break;
            case 'c': // Центр
                center_camera();
                continue;
            case 'q': // Выход
                printf("Выход...\n");
                return;
            default:
                printf("Неизвестная команда: %c\n", input);
                continue;
        }

        smooth_move(target_pan, target_tilt);
        printf("Новое положение: Pan=%d, Tilt=%d\n", current_pan, current_tilt);
    }
}

int main(int argc, char *argv[]) {
    // Инициализация pigpio
    if (gpioInitialise() < 0) {
        fprintf(stderr, "Ошибка инициализации pigpio\n");
        return 1;
    }

    // Установка режима пинов
    gpioSetMode(PAN_PIN, PI_OUTPUT);
    gpioSetMode(TILT_PIN, PI_OUTPUT);
//    gpioSetMode(CENTER_PIN, PI_INPUT);
//    gpioSetPullUpDown(CENTER_PIN, PI_PUD_UP);

    // Загрузка сохраненного состояния
    load_state();

    // Установка начального положения
    set_pwm(PAN_PIN, current_pan);
    set_pwm(TILT_PIN, current_tilt);

    // Обработка командной строки
    if (argc > 1) {
        process_command_line(argc, argv);
    } else {
        // Интерактивный режим
        interactive_mode();
    }

    // Сохранение состояния перед выходом
    save_state();

    // Остановка ШИМ и очистка
    gpioServo(PAN_PIN, 0);
    gpioServo(TILT_PIN, 0);
    gpioTerminate();

    return 0;
}