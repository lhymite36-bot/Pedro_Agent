<!-- keywords: exercise, practice, assignment, homework, itvedant, class, wingz, palindrome, prime, factorial, fibonacci, reverse string, vowels, largest, second largest, sort, fizzbuzz, armstrong, gcd, leap year, calculator, pattern, star pattern, word count, frequency, anagram, temperature, simple interest, even odd, swap, sum of digits, list, dictionary, string program, python program to, write a program -->
# Classic class exercises (short, natural answers)

How to answer for Pedro's class: a few lines of clean, runnable code, a tiny output example if asked, no long theory. Number the answers (Answer 1, Answer 2). Ungraded practice only; never graded or timed tests.

## Numbers
```python
# Even or odd
n = int(input("Enter a number: "))
print("Even" if n % 2 == 0 else "Odd")

# Factorial
n = 5
fact = 1
for i in range(2, n + 1):
    fact *= i
print(fact)          # 120

# Prime check
def is_prime(n):
    if n < 2:
        return False
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return False
    return True
print(is_prime(29))  # True

# Fibonacci (first 10)
a, b = 0, 1
for _ in range(10):
    print(a, end=" ")
    a, b = b, a + b

# Armstrong number (153 = 1**3 + 5**3 + 3**3)
n = 153
print(n == sum(int(d) ** len(str(n)) for d in str(n)))

# Sum of digits, GCD, leap year
print(sum(int(d) for d in str(1234)))        # 10
import math; print(math.gcd(12, 18))          # 6
year = 2028
print(year % 4 == 0 and (year % 100 != 0 or year % 400 == 0))

# Swap two numbers
a, b = 5, 10
a, b = b, a

# Simple interest
p, r, t = 10000, 5, 2
print(p * r * t / 100)
```

## Strings
```python
# Palindrome
s = "madam"
print("Palindrome" if s == s[::-1] else "Not a palindrome")
# (ignore case and spaces)
t = "".join(ch.lower() for ch in "A man a plan a canal Panama" if ch.isalnum())
print(t == t[::-1])

# Reverse a string, count vowels, count words
s = "hello world"
print(s[::-1])
print(sum(1 for ch in s.lower() if ch in "aeiou"))
print(len(s.split()))

# Anagram
print(sorted("listen") == sorted("silent"))

# Character frequency
from collections import Counter
print(Counter("banana"))      # Counter({'a': 3, 'n': 2, 'b': 1})

# Capitalise each word, remove spaces
print("pedro is learning".title())
print("a b c".replace(" ", ""))
```

## Lists and dictionaries
```python
nums = [4, 9, 1, 7, 9]
print(max(nums), min(nums), sum(nums) / len(nums))
print(sorted(set(nums))[-2])             # second largest -> 7
print(list(dict.fromkeys(nums)))         # remove duplicates, keep order
print([n for n in nums if n % 2 == 0])   # evens
print(nums[::-1])                        # reverse

# Sort without sort() (bubble sort)
a = [5, 2, 9, 1]
for i in range(len(a)):
    for j in range(len(a) - 1 - i):
        if a[j] > a[j + 1]:
            a[j], a[j + 1] = a[j + 1], a[j]
print(a)

# Word frequency in a sentence
text = "the cat and the hat"
freq = {}
for w in text.split():
    freq[w] = freq.get(w, 0) + 1
print(freq)

# Dictionary: add, update, delete, loop
student = {"name": "Asha", "marks": 80}
student["city"] = "Delhi"
student["marks"] = 85
del student["city"]
for key, value in student.items():
    print(key, value)

# Merge two lists into a dictionary
print(dict(zip(["a", "b"], [1, 2])))
```

## Patterns and loops
```python
# FizzBuzz
for i in range(1, 16):
    print("FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else i)

# Star triangle
for i in range(1, 6):
    print("*" * i)

# Multiplication table
n = 7
for i in range(1, 11):
    print(f"{n} x {i} = {n * i}")
```

## Functions, classes, files
```python
# Simple calculator
def calc(a, b, op):
    if op == "+": return a + b
    if op == "-": return a - b
    if op == "*": return a * b
    if op == "/": return a / b if b != 0 else "Cannot divide by zero"
    return "Unknown operator"

# Class and object
class Student:
    def __init__(self, name, marks):
        self.name = name
        self.marks = marks
    def grade(self):
        return "Pass" if self.marks >= 40 else "Fail"
s = Student("Asha", 72)
print(s.name, s.grade())

# Read and write a file
with open("notes.txt", "w", encoding="utf-8") as f:
    f.write("hello\n")
with open("notes.txt", encoding="utf-8") as f:
    print(f.read())

# Exception handling
try:
    n = int(input("Number: "))
    print(10 / n)
except ValueError:
    print("Please enter a number")
except ZeroDivisionError:
    print("Cannot divide by zero")
```

## Answer style reminder
Answer 1: the code (and output only if asked). One short natural sentence of explanation at most. No headings, no repeating the question, no "where to put it".
