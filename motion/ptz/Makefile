CC = gcc
CFLAGS = -Wall -Wextra
LDFLAGS = -lpigpio -lrt -lpthread
TARGET = ../ptz_control
SOURCES = ptz_control1.c

all: $(TARGET)

$(TARGET): $(SOURCES)
	$(CC) $(CFLAGS) -o $(TARGET) $(SOURCES) $(LDFLAGS)

clean:
	rm -f $(TARGET)

.PHONY: all clean